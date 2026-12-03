"""Redis 05: deterministic RDB write coverage and per-process THP probes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import random
import time

from bench import Redis, RedisError, emit, info, require, sleep_until


SEED = 20261201
KEYS, VALUE_BYTES = 32_768, 4_096
BATCHES, BATCH_SIZE, BATCH_NS = 200, 20, 10_000_000
WRITES, WINDOW_NS = BATCHES * BATCH_SIZE, BATCHES * BATCH_NS
PROBE_NS = 50_000_000
OFFSET, PATCH_BYTES = 32, 16
EXPECTED_CONFIG = {
    "save": "", "appendonly": "no", "maxmemory": "0", "maxmemory-policy": "noeviction",
    "rdbcompression": "yes", "rdbchecksum": "yes", "rdb-key-save-delay": "200",
    "dir": "/data", "dbfilename": "dump.rdb", "activedefrag": "no", "io-threads": "1",
}
INPUTS = Path("/inputs")
INPUT = INPUTS / "input.json"
PROC = Path("/proc/1")
DATA = PROC / "root/data"
CGROUP = PROC / "root/sys/fs/cgroup"
THP = Path("/sys/kernel/mm/transparent_hugepage")
COW_FIELDS = ("current_cow_size", "current_cow_peak", "current_cow_size_age")


def key(index):
    return f"r05:value:{index:05d}"


def value_hash(value):
    return sha256(value).hexdigest()


def create_input():
    """Prepare the same dataset and patch sequence before either matrix."""
    patches = random.Random(SEED + 2)
    return {
        "seed": SEED,
        "value": random.Random(SEED).randbytes(VALUE_BYTES).hex(),
        "spread": random.Random(SEED + 1).sample(range(KEYS), WRITES),
        "patches": patches.randbytes(WRITES * PATCH_BYTES).hex(),
    }


def proc_start(pid_path):
    # The command in parentheses may contain spaces. Field 22 is starttime in ticks.
    return int((pid_path / "stat").read_text().rsplit(") ", 1)[1].split()[19])


def huge_pages(stage):
    status = dict(line.split(":", 1) for line in (PROC / "status").read_text().splitlines())
    smaps = PROC / "smaps_rollup"
    try:
        lines = smaps.read_text().splitlines()
    except OSError:
        smaps = PROC / "smaps"
        lines = smaps.read_text().splitlines()
    sizes = [int(line.split()[1]) for line in lines if line.startswith("AnonHugePages:")]
    require(sizes, f"AnonHugePages missing from {smaps.name}")
    return {
        "stage": stage, "mono_ns": time.monotonic_ns(), "source": smaps.name,
        "start_ticks": proc_start(PROC), "thp_enabled": int(status["THP_enabled"]),
        "anon_huge_kib": sum(sizes), "policy": (THP / "enabled").read_text().strip(),
    }


def cgroup_memory():
    stats = dict(line.split() for line in (CGROUP / "memory.stat").read_text().splitlines())
    return {
        "memory_current": int((CGROUP / "memory.current").read_text()),
        "anon": int(stats["anon"]), "file": int(stats["file"]),
        "anon_thp": int(stats.get("anon_thp", 0)),
        "vm_loadavg": Path("/proc/loadavg").read_text().split()[:3],
    }


def check_instance(redis, mode):
    state = info(redis, "server", "persistence", "stats", "keyspace")
    config_reply = redis.command("CONFIG", "GET", *EXPECTED_CONFIG, "disable-thp")
    config = {k.decode(): v.decode() for k, v in zip(config_reply[::2], config_reply[1::2])}
    require(state["redis_version"] == "7.4.7" and platform.python_version() == "3.12.12",
            "unexpected Redis or Python version")
    require(state["process_id"] == "1", "shared PID namespace did not expose Redis as PID 1")
    require(config == {**EXPECTED_CONFIG, "disable-thp": mode}, f"unexpected config: {config}")
    return state, config


def require_empty(redis, state):
    files = sorted(path.name for path in DATA.iterdir())
    size = redis.command("DBSIZE")
    emit("empty", dbsize=size, files=files, run_id=state["run_id"],
         parent_start_ticks=proc_start(PROC), total_forks=int(state["total_forks"]))
    require(size == 0 and not files, "seed requires empty database and RDB directory")


def load(redis, spec):
    value = bytes.fromhex(spec["value"])
    require(spec["seed"] == SEED and len(value) == VALUE_BYTES, "unexpected dataset input")
    for first in range(0, KEYS, 64):
        writes = [("SET", key(index), value) for index in range(first, first + 64)]
        require(redis.pipeline(writes) == [b"OK"] * len(writes), "seed write failed")
    loaded_at = time.monotonic_ns()
    checks = []
    for index in (0, KEYS // 2, KEYS - 1):
        length, encoding, ttl, payload = redis.pipeline([
            ("STRLEN", key(index)), ("OBJECT", "ENCODING", key(index)),
            ("PTTL", key(index)), ("GET", key(index)),
        ])
        require((length, encoding, ttl, payload) == (VALUE_BYTES, b"raw", -1, value),
                f"unexpected value, encoding or TTL at {index}")
        checks.append({"index": index, "length": length, "encoding": encoding.decode(), "pttl": ttl})
    dbsize = redis.command("DBSIZE")
    keyspace = info(redis, "keyspace").get("db0")
    require(dbsize == KEYS and f"keys={KEYS},expires=0," in keyspace, "dataset count or TTL mismatch")
    emit("dataset", dbsize=dbsize, db0=keyspace, key_first=key(0), key_last=key(KEYS - 1),
         logical_bytes=KEYS * VALUE_BYTES, seed=SEED, value_sha256=value_hash(value),
         patch_sha256=value_hash(bytes.fromhex(spec["patches"])), key_checks=checks,
         last_set_ack_ns=loaded_at)
    return loaded_at


def sample(redis, stage, due_ns):
    queried = time.monotonic_ns()
    state = info(redis, "server", "persistence")
    child_pids = (PROC / "task/1/children").read_text().split()
    children = []
    for child in child_pids:
        try:
            children.append([int(child), proc_start(Path("/proc") / child)])
        except FileNotFoundError:
            children.append([int(child), None])
    return {
        "stage": stage, "due_ns": due_ns, "query_ns": queried,
        "observed_ns": time.monotonic_ns(), "run_id": state["run_id"],
        "parent_start_ticks": proc_start(PROC), "children": children,
        "in_progress": int(state["rdb_bgsave_in_progress"]),
        **{name: int(state[name]) for name in COW_FIELDS}, **cgroup_memory(),
    }


def make_batches(spec, coverage):
    """Pre-encode RESP writes so 10 ms scheduling covers I/O rather than formatting."""
    if coverage == "zero":
        return []
    spread = spec["spread"]
    patches = bytes.fromhex(spec["patches"])
    require(len(spread) == WRITES and len(set(spread)) == WRITES, "invalid spread trajectory")
    require(len(patches) == WRITES * PATCH_BYTES, "invalid patch length")
    batches = []
    for first in range(0, WRITES, BATCH_SIZE):
        indexes = []
        wire = []
        for index in range(first, first + BATCH_SIZE):
            target = spread[index % 32] if coverage == "focused" else spread[index]
            name = key(target).encode()
            patch = patches[index * PATCH_BYTES:(index + 1) * PATCH_BYTES]
            wire.append(b"*4\r\n$8\r\nSETRANGE\r\n$%d\r\n%s\r\n$2\r\n32\r\n$16\r\n%s\r\n"
                        % (len(name), name, patch))
            indexes.append(target)
        batches.append((indexes, b"".join(wire)))
    return batches


def write_batches(redis, batches, start_ns):
    end_ns = start_ns + WINDOW_NS
    rows = []
    for index, (targets, wire) in enumerate(batches):
        planned_ns = start_ns + index * BATCH_NS
        sleep_until(planned_ns)
        sent_ns = time.monotonic_ns()
        acks = []
        row = {"batch": index, "targets": targets, "planned_ns": planned_ns,
               "sent_ns": None, "ack_ns": acks}
        if sent_ns < end_ns:
            row["sent_ns"] = sent_ns
            try:
                redis.connection.sendall(wire)
                for _ in targets:
                    require(redis.reply() == VALUE_BYTES, "unexpected SETRANGE length")
                    acks.append(time.monotonic_ns())
            except (OSError, RedisError) as error:
                row["error"] = str(error)
                rows.append(row)
                break
        rows.append(row)
    return rows


def setrange_calls(redis):
    calls = info(redis, "commandstats").get("cmdstat_setrange", "calls=0")
    return int(calls.split(",", 1)[0].split("=", 1)[1])


def await_rdb(redis, before):
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        after = info(redis, "server", "persistence", "stats")
        if after["rdb_bgsave_in_progress"] == "0":
            saved = (DATA / "dump.rdb").stat()
            record = {
                "run_id": after["run_id"], "forks_before": int(before["total_forks"]),
                "forks_after": int(after["total_forks"]),
                "status": after["rdb_last_bgsave_status"],
                "last_cow_bytes": int(after["rdb_last_cow_size"]),
                "rdb_bytes": saved.st_size, "rdb_last_bgsave_time_sec": int(after["rdb_last_bgsave_time_sec"]),
            }
            emit("rdb_done", **record)
            require(record["status"] == "ok" and record["run_id"] == before["run_id"]
                    and record["forks_after"] - record["forks_before"] == 1,
                    "did not observe exactly one successful BGSAVE on the same instance")
            return record
        time.sleep(0.05)
    raise RedisError("BGSAVE timed out")


def measure(redis, arm, mode, coverage):
    before, config = check_instance(redis, mode)
    require_empty(redis, before)
    emit("arm", name=arm, redis=before["redis_version"], python=platform.python_version(), config=config,
         page_bytes=os.sysconf("SC_PAGE_SIZE"), pmd_bytes=int((THP / "hpage_pmd_size").read_text()),
         memory_max=(CGROUP / "memory.max").read_text().strip(),
         cpu_max=(CGROUP / "cpu.max").read_text().strip(), patch_offset=OFFSET, patch_bytes=PATCH_BYTES)
    require(before["total_forks"] == "0" and before["rdb_bgsave_in_progress"] == "0", "not a new Redis process")
    spec = json.loads(INPUT.read_text())
    batches = make_batches(spec, coverage)

    with Redis("rdb") as writer, ThreadPoolExecutor(max_workers=1) as pool:
        calls_before = setrange_calls(redis)
        loaded_at = load(redis, spec)
        postseed = huge_pages("after_seed")
        emit("thp", **postseed)
        sleep_until(loaded_at + 1_000_000_000)
        presave = huge_pages("before_bgsave")
        emit("thp", **presave)

        sent = time.monotonic_ns()
        reply = redis.command("BGSAVE")
        replied = time.monotonic_ns()
        emit("bgsave", send_ns=sent, ack_ns=replied, reply=reply.decode())
        require(reply == b"Background saving started", "BGSAVE did not start")
        first = sample(redis, "start", None)
        require(first["in_progress"] == 1 and len(first["children"]) == 1, f"start probe failed: {first}")
        # The confirmed active probe opens the 2-second window. All threads share this monotonic clock.
        start_ns, wall_ns = time.monotonic_ns(), time.time_ns()
        end_ns = start_ns + WINDOW_NS
        future = pool.submit(write_batches, writer, batches, start_ns)
        probes = [first]
        for due in range(start_ns + PROBE_NS, end_ns, PROBE_NS):
            sleep_until(due)
            probes.append(sample(redis, "during", due))
        sleep_until(end_ns)
        probes.append(sample(redis, "end", end_ns))
        postwindow = huge_pages("after_window")
        rows = future.result()

    emit("window", start_ns=start_ns, end_ns=end_ns, wall_start_ns=wall_ns,
         wall_end_ns=wall_ns + WINDOW_NS, probe_ns=PROBE_NS)
    for probe in probes:
        emit("probe", **probe)
    emit("thp", **postwindow)
    for row in rows:
        emit("batch", **row)

    done = await_rdb(redis, before)
    calls = setrange_calls(redis) - calls_before
    success = [target for row in rows for target, ack in zip(row["targets"], row["ack_ns"])
               if start_ns <= row["sent_ns"] <= ack < end_ns]
    unique = len(set(success))
    coverage_ok = {"zero": not success and calls == 0, "focused": unique == 32,
                   "spread": unique == len(success)}[coverage]
    require(all(row.get("error") is None for row in rows), "writer encountered a failed batch")
    require(calls == sum(len(row["ack_ns"]) for row in rows), "server SETRANGE calls differ from observed replies")
    require(coverage_ok and (coverage == "zero" or len(success) >= 3960), f"invalid write budget: {len(success)=}, {unique=}")
    require(all(probe["in_progress"] == 1 and probe["run_id"] == before["run_id"]
                and probe["parent_start_ticks"] == first["parent_start_ticks"]
                and probe["children"] == first["children"] for probe in probes)
            and first["children"][0][1] is not None, "instance or RDB child changed in sampling window")
    expected_thp = 0 if mode == "yes" else 1
    require(all(thp["thp_enabled"] == expected_thp and thp["policy"] == presave["policy"]
                and thp["start_ticks"] == first["parent_start_ticks"]
                for thp in (postseed, presave, postwindow)), "unexpected THP mode, policy or process")
    emit("result", arm=arm, run_id=before["run_id"], success=len(success), unique=unique,
         server_setrange_calls=calls, observed_peak_bytes=max(p["current_cow_peak"] for p in probes),
         last_cow_bytes=done["last_cow_bytes"], pre_anon_huge_kib=presave["anon_huge_kib"])


def reset(redis):
    before = info(redis, "server", "persistence", "stats")
    require(before["rdb_bgsave_in_progress"] == "0", "RDB child is still active")
    files = sorted(path.name for path in DATA.iterdir())
    before_size = redis.command("DBSIZE")
    require(redis.command("FLUSHDB", "SYNC") == b"OK", "FLUSHDB failed")
    (DATA / "dump.rdb").unlink(missing_ok=True)
    for path in DATA.glob("temp-*.rdb"):
        path.unlink()
    after = info(redis, "server", "persistence", "stats")
    emit("reset", before_run_id=before["run_id"], after_run_id=after["run_id"],
         before_dbsize=before_size, after_dbsize=redis.command("DBSIZE"),
         before_files=files, after_files=sorted(path.name for path in DATA.iterdir()))
    require(before["run_id"] == after["run_id"], "reset changed instance")
    require_empty(redis, after)


def compare():
    arms = ("A-zero", "A-focused", "A-spread", "B-yes", "B-no")
    traces = {}
    for arm in arms:
        traces[arm] = [json.loads(line) for line in (INPUTS / f"{arm}.jsonl").read_text().splitlines()]

    results = {arm: next(row for row in trace if row["record"] == "result")
               for arm, trace in traces.items()}
    require(len({r["run_id"] for r in results.values()}) == len(arms), "Redis instance reused between arms")
    focused, spread = results["A-focused"], results["A-spread"]
    yes, no = results["B-yes"], results["B-no"]
    require(abs(focused["success"] - spread["success"]) <= 40, "A write counts diverged")
    require(abs(yes["success"] - no["success"]) <= 40, "B write counts diverged")

    # Compare successful key coverage batch by batch, including any partially acknowledged batch.
    successes = {}
    for arm in ("B-yes", "B-no"):
        trace = traces[arm]
        window = next(row for row in trace if row["record"] == "window")
        successes[arm] = [
            [target for target, ack in zip(row["targets"], row["ack_ns"])
             if window["start_ns"] <= row["sent_ns"] <= ack < window["end_ns"]]
            for row in trace if row["record"] == "batch"
        ]
    require(successes["B-yes"] == successes["B-no"], "B successful target coverage differed by batch")

    presave = [next(row for row in traces[arm] if row["record"] == "thp" and row["stage"] == "before_bgsave")
               for arm in arms]
    pmd_bytes = [next(row["pmd_bytes"] for row in traces[arm] if row["record"] == "arm") for arm in arms]
    require(len({row["policy"] for row in presave}) == 1 and len(set(pmd_bytes)) == 1, "VM THP policy changed")
    huge_delta_bytes = (no["pre_anon_huge_kib"] - yes["pre_anon_huge_kib"]) * 1024
    emit("comparison",
         focused_minus_zero_bytes=focused["last_cow_bytes"] - results["A-zero"]["last_cow_bytes"],
         spread_minus_zero_bytes=spread["last_cow_bytes"] - results["A-zero"]["last_cow_bytes"],
         spread_minus_focused_bytes=spread["last_cow_bytes"] - focused["last_cow_bytes"],
         thp_no_minus_yes_bytes=no["last_cow_bytes"] - yes["last_cow_bytes"],
         thp_anon_huge_delta_bytes=huge_delta_bytes, pmd_bytes=pmd_bytes[0],
         thp_matched_batches=len(successes["B-yes"]))
    require(huge_delta_bytes >= pmd_bytes[0], "THP intervention did not create a PMD-sized gap")


def main():
    parser = argparse.ArgumentParser()
    actions = parser.add_subparsers(dest="action", required=True)
    for name in ("seed", "ping", "reset"):
        actions.add_parser(name)
    actions.add_parser("compare")
    run = actions.add_parser("run")
    run.add_argument("arm")
    run.add_argument("mode", choices=("yes", "no"))
    run.add_argument("coverage", choices=("zero", "focused", "spread"))
    args = parser.parse_args()
    if args.action == "seed":
        print(json.dumps(create_input(), separators=(",", ":")))
        return
    if args.action == "compare":
        compare()
        return
    with Redis("rdb") as redis:
        if args.action == "ping":
            require(redis.command("PING") == b"PONG", "Redis PING failed")
            state = info(redis, "server")
            emit("ready", redis=state["redis_version"], run_id=state["run_id"], python=platform.python_version())
        elif args.action == "reset":
            reset(redis)
        else:
            measure(redis, args.arm, args.mode, args.coverage)


if __name__ == "__main__":
    main()
