"""Redis 7.4.7 persistence probes with a small standard-library RESP2 client."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import math
from pathlib import Path
import platform
import random
import socket
from statistics import median
import time

PORT = 6379
SEED = 20261201
VALUE = random.Random(SEED).randbytes(4096)
SMALL, LARGE = 4096, 32768
FORK_REPEATS = 3
PROBE_INTERVAL_NS = 4_000_000
WRITE_BATCHES, WRITE_BATCH_SIZE = 200, 20
WRITE_INTERVAL_NS = 10_000_000
WRITE_COUNT = WRITE_BATCHES * WRITE_BATCH_SIZE
COW_SAVE_DELAY_US = 200
COW_WATCH_TIMEOUT_S = 120
WRITE_OFFSET = 32
WRITE_BYTES = 16
DISTRIBUTED = random.Random(SEED + 1).sample(range(LARGE), WRITE_COUNT)
BEFORE_KEY, AFTER_KEY = "r03:marker:before", "r03:marker:after"
COMMAND = {"rdb": "BGSAVE", "aof": "BGREWRITEAOF"}
START_REPLY = {"rdb": b"Background saving started", "aof": b"Background append only file rewriting started"}
ACTIVE = {"rdb": "rdb_bgsave_in_progress", "aof": "aof_rewrite_in_progress"}
LAST_STATUS = {"rdb": "rdb_last_bgsave_status", "aof": "aof_last_bgrewrite_status"}


class RedisError(Exception):
    pass


class Redis:
    def __init__(self, mode):
        self.connection = socket.create_connection((mode, PORT), timeout=8)
        self.reader = self.connection.makefile("rb")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.reader.close()
        self.connection.close()

    def reply(self):
        line = self.reader.readline()
        if not line.endswith(b"\r\n"):
            raise RedisError(f"invalid RESP line {line[:80]!r}")
        kind, value = line[:1], line[1:-2]
        if kind == b"+":
            return value
        if kind == b"-":
            raise RedisError(value.decode(errors="replace"))
        if kind == b":":
            return int(value)
        if kind == b"$":
            length = int(value)
            if length == -1:
                return None
            data = self.reader.read(length + 2)
            if len(data) == length + 2 and data.endswith(b"\r\n"):
                return data[:-2]
        if kind == b"*":
            return [self.reply() for _ in range(int(value))]
        raise RedisError(f"invalid RESP reply {line[:80]!r}")

    def pipeline(self, commands):
        encoded = []
        for command in commands:
            args = [part if isinstance(part, bytes) else str(part).encode() for part in command]
            encoded.append(b"*%d\r\n" % len(args) + b"".join(
                b"$%d\r\n" % len(part) + part + b"\r\n" for part in args
            ))
        self.connection.sendall(b"".join(encoded))
        return [self.reply() for _ in commands]

    def command(self, *parts):
        return self.pipeline([parts])[0]


def emit(record, **fields):
    print(json.dumps({"record": record, **fields}, separators=(",", ":")), flush=True)


def require(condition, message):
    if not condition:
        raise RedisError(message)


def info(redis, *sections):
    raw = redis.command("INFO", *sections)
    return dict(line.split(":", 1) for line in raw.decode().splitlines() if ":" in line)


def config(redis):
    fields = (
        "save", "appendonly", "appendfsync", "auto-aof-rewrite-percentage",
        "aof-use-rdb-preamble", "rdbcompression", "rdb-key-save-delay", "dir",
        "dbfilename", "appenddirname", "maxmemory", "maxmemory-policy", "io-threads",
    )
    raw = redis.command("CONFIG", "GET", *fields)
    return {key.decode(): val.decode() for key, val in zip(raw[::2], raw[1::2], strict=True)}


def status(redis, mode):
    state = info(redis, "server", "memory", "persistence", "stats")
    return {
        "mode": mode, "run_id": state["run_id"], "redis": state["redis_version"],
        "python": platform.python_version(), "config": config(redis),
        "dbsize": redis.command("DBSIZE"), "used_memory": int(state["used_memory"]),
        "used_memory_rss": int(state["used_memory_rss"]),
        "total_forks": int(state["total_forks"]), "evicted_keys": int(state["evicted_keys"]),
        "expired_keys": int(state["expired_keys"]),
    }


def require_config(redis, mode, delay):
    expected = {
        "save": "", "appendonly": "no" if mode == "rdb" else "yes",
        "rdbcompression": "yes", "rdb-key-save-delay": str(delay), "dir": "/data",
        "dbfilename": "dump.rdb", "maxmemory": "0", "io-threads": "1",
    }
    if mode == "aof":
        expected.update({
            "appendfsync": "everysec", "auto-aof-rewrite-percentage": "0",
            "aof-use-rdb-preamble": "yes", "appenddirname": "appendonlydir",
        })
    actual = config(redis)
    require(all(actual.get(key) == val for key, val in expected.items()), f"unexpected {mode} config: {actual}")
    return actual


def key(index):
    return f"r03:value:{index:05d}"


def load_keys(redis, mode, count):
    require(redis.command("FLUSHDB", "SYNC") == b"OK", "FLUSHDB failed")
    for first in range(0, count, 64):
        commands = [("SET", key(index), VALUE) for index in range(first, min(first + 64, count))]
        require(redis.pipeline(commands) == [b"OK"] * len(commands), "seed write failed")
    state = status(redis, mode)
    for index in (0, count // 2, count - 1):
        length, encoding, ttl = redis.pipeline([
            ("STRLEN", key(index)), ("OBJECT", "ENCODING", key(index)), ("PTTL", key(index)),
        ])
        require((length, encoding, ttl) == (len(VALUE), b"raw", -1), f"unexpected object at index {index}")
    require(state["dbsize"] == count, "unexpected seeded key count")
    emit("dataset", keys=count, key_format=key(0), value_bytes=len(VALUE), value_sha256=sha256(VALUE).hexdigest(),
         logical_bytes=count * len(VALUE), seed=SEED, **state)


def reset(redis, mode):
    before = status(redis, mode)
    require(redis.command("FLUSHDB", "SYNC") == b"OK", "reset FLUSHDB failed")
    after = status(redis, mode)
    emit("reset", before_dbsize=before["dbsize"], before_run_id=before["run_id"], **after)
    require(after["dbsize"] == 0 and before["run_id"] == after["run_id"], "reset failed to retain an empty live instance")


def sleep_until(target_ns):
    delay_ns = target_ns - time.monotonic_ns()
    if delay_ns > 0:
        time.sleep(delay_ns / 1_000_000_000)


def boot_time_ns():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def micros(ns):
    return round(ns / 1000, 1)


def start_job(redis, mode):
    state = info(redis, "persistence", "stats")
    require(all(state[field] == "0" for field in ACTIVE.values()), f"{mode} has an existing persistence job")
    start_ns = time.monotonic_ns()
    reply = redis.command(COMMAND[mode])
    ack_ns = time.monotonic_ns()
    require(reply == START_REPLY[mode], f"{COMMAND[mode]} returned {reply!r}")
    return int(state["total_forks"]), start_ns, ack_ns


def watch_job(redis, mode, forks_before, ack_ns, interval, keep_samples=False, timeout_s=30):
    samples = []
    while True:
        state = info(redis, "persistence", "stats")
        observed = time.monotonic_ns()
        active = int(state[ACTIVE[mode]])
        if keep_samples:
            samples.append([
                micros(observed - ack_ns), active, int(state["current_cow_size"]),
                int(state["current_cow_peak"]), int(state["current_cow_size_age"]),
            ])
        if not active:
            break
        if observed - ack_ns >= timeout_s * 1_000_000_000:
            emit("watch_timeout", mode=mode, timeout_s=timeout_s, progress=state.get("current_fork_perc"),
                 saved_keys=state.get("current_save_keys_processed"), cow_timeline=samples)
            raise RedisError(f"{mode} background job timed out")
        time.sleep(interval)
    require(int(state["total_forks"]) == forks_before + 1, f"{mode} did not fork exactly once")
    require(state[LAST_STATUS[mode]] == "ok", f"{mode} background job failed")
    require(state["aof_last_write_status"] == "ok", "AOF write error")
    return {
        "forks_before": forks_before, "forks_after": int(state["total_forks"]),
        "latest_fork_usec": int(state["latest_fork_usec"]),
        "observed_idle_after_ack_us": micros(observed - ack_ns),
        "trigger_to_observed_idle_us": None, "final_cow_bytes": int(state[f"{mode}_last_cow_size"]),
        "sampled_redis_cow_peak_bytes": max((row[3] for row in samples), default=None),
        "cow_timeline": samples,
    }


def probe(redis, target_ns):
    samples = []
    for step in range(-275, 275):
        due = target_ns + step * PROBE_INTERVAL_NS
        sleep_until(due)
        dispatched = time.monotonic_ns()
        if dispatched >= due + PROBE_INTERVAL_NS:
            samples.append((due, None, None))
            continue
        require(redis.command("PING") == b"PONG", "latency probe failed")
        samples.append((due, dispatched, time.monotonic_ns()))
    return samples


def quantiles(values):
    ordered = sorted(values)
    if not ordered:
        return {}
    return {name: micros(ordered[math.ceil(len(ordered) * factor) - 1])
            for name, factor in (("p95", .95), ("p99", .99), ("max", 1))}


def probe_stats(samples, start, end):
    slots = [row for row in samples if start <= row[0] < end]
    sent = [row for row in slots if row[1] is not None]
    return {
        "planned": len(slots), "dispatched": len(sent), "missed": len(slots) - len(sent),
        "rtt_us": quantiles(done - dispatch for _, dispatch, done in sent),
        "due_to_reply_us": quantiles(done - due for due, _, done in sent),
        "scheduler_us": quantiles(dispatch - due for due, dispatch, _ in sent),
    }


def fork_trials(redis, mode):
    applied = require_config(redis, mode, 0)
    require(redis.command("DBSIZE") == SMALL, "run needs the small dataset from seed")
    for size in (SMALL, LARGE):
        if size == LARGE:
            load_keys(redis, mode, size)
        durations = []
        for trial in range(1, FORK_REPEATS + 1):
            with Redis(mode) as latency, ThreadPoolExecutor(max_workers=1) as pool:
                target = time.monotonic_ns() + 1_200_000_000
                future = pool.submit(probe, latency, target)
                sleep_until(target)
                prior, called, ack = start_job(redis, mode)
                observation = watch_job(redis, mode, prior, ack, 0.01)
                samples = future.result()
            durations.append(observation["latest_fork_usec"])
            ns = 1_000_000_000
            before = probe_stats(samples, called - ns, called)
            after = probe_stats(samples, called, called + ns)
            require(before["dispatched"] and after["dispatched"], "empty latency probe window")
            emit("fork", mode=mode, keys=size, iteration=trial, probe_period_us=micros(PROBE_INTERVAL_NS),
                 trigger_cmd=COMMAND[mode], trigger_ack_us=micros(ack - called),
                 before=before, after=after, config=applied,
                 **{**observation, "trigger_to_observed_idle_us": round(
                     micros(ack - called) + observation["observed_idle_after_ack_us"], 1
                 )})
            emit("probe_timeline", mode=mode, keys=size, iteration=trial,
                 time_columns="planned_us,dispatch_us,reply_us relative to trigger send",
                 samples=[[None if value is None else micros(value - called) for value in row] for row in samples])
        emit("fork_set", mode=mode, keys=size, latest_fork_usec=durations, median_usec=median(durations))


def writes(redis, indices, start_ns):
    completed = []
    batches = []
    for batch in range(WRITE_BATCHES):
        due = start_ns + batch * WRITE_INTERVAL_NS
        sleep_until(due)
        sent = time.monotonic_ns()
        if sent >= due + WRITE_INTERVAL_NS:
            batches.append([micros(due - start_ns), None, None, 0])
            continue
        first = batch * WRITE_BATCH_SIZE
        targets = indices[first:first + WRITE_BATCH_SIZE]
        commands = [("SETRANGE", key(index), WRITE_OFFSET, (first + offset).to_bytes(WRITE_BYTES, "big"))
                    for offset, index in enumerate(targets)]
        replies = redis.pipeline(commands)
        ack = time.monotonic_ns()
        require(replies == [len(VALUE)] * len(targets), "SETRANGE changed value length")
        completed.extend(targets)
        batches.append([micros(due - start_ns), micros(sent - start_ns), micros(ack - start_ns), len(replies)])
    return completed, batches


def cgroup_memory(mode, start_ns, end_ns):
    with Path(f"/telemetry/{mode}.memory").open() as data:
        all_samples = [[round(float(fields[0]) * 1_000_000_000), *map(int, fields[1:])]
                       for line in data if line.endswith("\n") and len(fields := line.split()) == 4]
    baseline = [row for row in all_samples if start_ns - 300_000_000 <= row[0] < start_ns]
    during = [row for row in all_samples if start_ns <= row[0] <= end_ns]
    span = [all_samples[0][0], all_samples[-1][0]] if all_samples else []
    if not baseline or not during:
        emit("cgroup_alignment_error", mode=mode, start_boottime_ns=start_ns, end_boottime_ns=end_ns,
             sample_span_boottime_ns=span, samples=len(all_samples),
             baseline_samples=len(baseline), during_samples=len(during))
        raise RedisError("missing aligned cgroup samples")
    return {
        "memory_baseline_bytes": baseline[-1][1], "memory_peak_bytes": max(row[1] for row in during),
        "source_sample_span_boottime_ns": span, "source_sample_count": len(all_samples),
        "baseline_sample_count": len(baseline), "during_sample_count": len(during),
        "max_sample_gap_ms": round(max(end[0] - start[0] for start, end in zip(
            baseline + during, (baseline + during)[1:]
        )) / 1_000_000, 1),
        "anon_baseline_bytes": baseline[-1][2], "anon_peak_bytes": max(row[2] for row in during),
        "file_baseline_bytes": baseline[-1][3], "file_peak_bytes": max(row[3] for row in during),
        "memory_timeline_rows_ms_bytes_anon_file": [
            [round((row[0] - start_ns) / 1_000_000, 1), *row[1:]] for row in baseline + during
        ],
    }


def cow_trial(redis, mode, pattern, indices):
    require(redis.command("CONFIG", "SET", "rdb-key-save-delay", COW_SAVE_DELAY_US) == b"OK", "cannot set test delay")
    load_keys(redis, mode, LARGE)
    applied = require_config(redis, mode, COW_SAVE_DELAY_US)
    time.sleep(0.35)
    with Redis(mode) as writer, Redis(mode) as monitor, ThreadPoolExecutor(max_workers=1) as pool:
        before_boot = boot_time_ns()
        prior, called, ack = start_job(redis, mode)
        future = pool.submit(watch_job, monitor, mode, prior, ack, 0.05, True, COW_WATCH_TIMEOUT_S)
        start_state = info(redis, "persistence", "stats")
        start = time.monotonic_ns() + 10_000_000
        completed, batches = writes(writer, indices, start)
        deadline = start + WRITE_BATCHES * WRITE_INTERVAL_NS
        sleep_until(deadline)
        end_state = info(redis, "persistence", "stats")
        emit("cow_overlap", mode=mode, pattern=pattern, writes=len(completed), unique_keys=len(set(completed)),
             window_start_after_ack_us=micros(start - ack), window_end_after_ack_us=micros(deadline - ack),
             active_before=int(start_state[ACTIVE[mode]]), active_after=int(end_state[ACTIVE[mode]]),
             batches_due_sent_ack_us_count=batches)
        observation = future.result()
        observed_idle_boot = boot_time_ns()
    overlap = (start_state[ACTIVE[mode]] == end_state[ACTIVE[mode]] == "1"
               and int(start_state["total_forks"]) == int(end_state["total_forks"]) == prior + 1)
    expected_unique = 32 if pattern == "concentrated" else len(completed)
    ack_before_deadline = sum(row[3] for row in batches if row[2] is not None and row[2] <= micros(deadline - start))
    emit("cow", mode=mode, pattern=pattern, config=applied, keys=LARGE,
         planned=WRITE_COUNT, completed=len(completed), unique_keys=len(set(completed)), payload_bytes=len(completed) * WRITE_BYTES,
         planned_window_us=micros(deadline - start), completed_within_window=ack_before_deadline,
         window_start_after_ack_us=micros(start - ack), window_end_after_ack_us=micros(deadline - ack),
         active_before=int(start_state[ACTIVE[mode]]), active_after=int(end_state[ACTIVE[mode]]),
         forks_at_start=int(start_state["total_forks"]), forks_at_end=int(end_state["total_forks"]), overlap=overlap,
         start_boottime_ns=before_boot, end_boottime_ns=observed_idle_boot,
         **{**observation, "trigger_to_observed_idle_us": round(
             micros(ack - called) + observation["observed_idle_after_ack_us"], 1
         )})
    require(overlap, f"{mode} child did not span the write window")
    require(ack_before_deadline >= WRITE_COUNT * .99 and len(set(completed)) == expected_unique,
            f"{mode} {pattern} misses fixed write-window or unique key requirement")
    return ack_before_deadline


def cow_trials(redis, mode):
    concentrated = [DISTRIBUTED[index % 32] for index in range(WRITE_COUNT)]
    try:
        first = cow_trial(redis, mode, "concentrated", concentrated)
        second = cow_trial(redis, mode, "distributed", DISTRIBUTED)
        require(abs(first - second) <= WRITE_COUNT * .01, f"{mode} COW write throughput differed by more than 1%")
    finally:
        redis.command("CONFIG", "SET", "rdb-key-save-delay", 0)


def report_cgroup(mode):
    path = Path(f"/telemetry/{mode}.cow.jsonl")
    records = [json.loads(line) for line in path.read_text().splitlines() if line.startswith("{")]
    trials = [row for row in records if row["record"] == "cow"]
    require([row["pattern"] for row in trials] == ["concentrated", "distributed"], "missing COW measurements")
    for row in trials:
        memory = cgroup_memory(mode, row["start_boottime_ns"], row["end_boottime_ns"])
        emit("cow_memory", mode=mode, pattern=row["pattern"], **memory)


def recovery_prepare(redis, mode):
    require_config(redis, mode, 0)
    load_keys(redis, mode, SMALL)
    require(redis.command("SET", BEFORE_KEY, "before-fork") == b"OK", "before marker write failed")
    prior, called, ack = start_job(redis, mode)
    require(redis.command("SET", AFTER_KEY, "after-fork") == b"OK", "after marker write failed")
    sync = redis.command("WAITAOF", 1, 0, 5000) if mode == "aof" else None
    observation = watch_job(redis, mode, prior, ack, 0.01)
    actual = [value.decode() if value is not None else None for value in redis.command("MGET", BEFORE_KEY, AFTER_KEY)]
    emit("recovery_prepare", mode=mode, before_restart=actual, waitaof=sync, trigger_ack_us=micros(ack - called),
         **observation)
    require(actual == ["before-fork", "after-fork"] and (mode == "rdb" or sync == [1, 0]), "recovery precondition failed")


def recovery_verify(redis, mode, previous):
    state = status(redis, mode)
    actual = [value.decode() if value is not None else None for value in redis.command("MGET", BEFORE_KEY, AFTER_KEY)]
    expected = ["before-fork", None if mode == "rdb" else "after-fork"]
    emit("recovery_verify", trigger_time="before/after Fork", previous_run_id=previous,
         expected=expected, actual=actual, **state)
    require(state["run_id"] != previous, f"{mode} Redis did not restart")
    require(actual == expected, f"{mode} restored unexpected markers: {actual}")
    require(state["dbsize"] == SMALL + (1 if mode == "rdb" else 2), f"{mode} restored wrong key count")


def wait_ready(mode):
    deadline = time.monotonic() + 20
    while True:
        try:
            with Redis(mode) as redis:
                require(redis.command("PING") == b"PONG", "PING did not return PONG")
            return
        except (OSError, RedisError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(.1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=(
        "ping", "seed", "status", "reset", "id", "fork", "cow", "cgroup", "recovery_prepare", "recovery_verify",
    ))
    parser.add_argument("mode", choices=COMMAND)
    parser.add_argument("previous_run_id", nargs="?")
    args = parser.parse_args()
    mode = args.mode
    if args.action == "cgroup":
        report_cgroup(mode)
        return
    wait_ready(mode)
    if args.action == "ping":
        emit("ping", mode=mode, reply="PONG")
        return
    with Redis(mode) as redis:
        if args.action == "seed":
            require(redis.command("DBSIZE") == 0, "seed needs an empty DB0")
            emit("seed_empty", **status(redis, mode))
            load_keys(redis, mode, SMALL)
        elif args.action == "status":
            emit("status", **status(redis, mode))
        elif args.action == "reset":
            reset(redis, mode)
        elif args.action == "id":
            print(info(redis, "server")["run_id"])
        elif args.action == "fork":
            fork_trials(redis, mode)
        elif args.action == "cow":
            cow_trials(redis, mode)
        elif args.action == "recovery_prepare":
            recovery_prepare(redis, mode)
        else:
            recovery_verify(redis, mode, args.previous_run_id)


if __name__ == "__main__":
    main()
