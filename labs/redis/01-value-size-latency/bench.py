"""Redis 01 的固定速率客户端及观测采集。仅使用 Python 标准库。"""

import argparse
import asyncio
from contextlib import ExitStack, contextmanager
import json
import math
from pathlib import Path
import platform
import socket
import subprocess
import sys
import time


HOST, PORT = "redis", 6379
PROBE = (b"lab:redis:01:probe", b"p", 16)
SMALL = (b"lab:redis:01:load:a", b"a", 1_024)
LARGE = (b"lab:redis:01:load:b", b"b", 524_288)
INPUTS = (PROBE, SMALL, LARGE)
KEYS = tuple(key for key, _, _ in INPUTS)
GROUPS = {"idle": None, "small": SMALL, "large": LARGE}
ORDER = ("idle", "small", "large", "large", "small", "idle")
PROBE_RATE = 200
WARMUP_SECONDS = 2
SAMPLE_SECONDS = 6
IO_TIMEOUT = 2
NS_PER_SECOND = 1_000_000_000


class RedisError(Exception):
    """Redis 返回了 RESP 错误。"""


def encode(*args):
    return b"*%d\r\n" % len(args) + b"".join(
        b"$%d\r\n%s\r\n" % (len(arg), arg) for arg in args
    )


def read_reply(stream):
    line = stream.readline()
    if not line.endswith(b"\r\n"):
        raise ValueError("incomplete RESP header")
    kind = line[:1]
    value = line[1:-2]
    if kind == b"+":
        return value
    if kind == b"-":
        raise RedisError(value.decode())
    if kind == b":":
        return int(value)
    if kind == b"$":
        length = int(value)
        if length == -1:
            return None
        payload = stream.read(length + 2)
        if len(payload) != length + 2 or payload[-2:] != b"\r\n":
            raise ValueError("incomplete RESP bulk reply")
        return payload[:-2]
    if kind == b"*":
        return [read_reply(stream) for _ in range(int(value))]
    raise ValueError(f"unexpected RESP type: {kind!r}")


@contextmanager
def control():
    with socket.create_connection((HOST, PORT), IO_TIMEOUT) as conn, conn.makefile("rb") as stream:
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        def command(*args):
            conn.sendall(encode(*args))
            return read_reply(stream)

        yield command


def pairs(items):
    return dict(zip(items[::2], items[1::2], strict=True))


def info(command, section):
    raw = command(b"INFO", section).decode()
    return dict(line.split(":", 1) for line in raw.splitlines() if ":" in line)


def dataset(command):
    return {
        "dbsize": command(b"DBSIZE"),
        "keys": [
            {
                "name": key.decode(),
                "bytes": command(b"STRLEN", key),
                "ttl_ms": command(b"PTTL", key),
            }
            for key in KEYS
        ],
    }


def ensure_input(data):
    if data["dbsize"] != len(INPUTS):
        raise ValueError(f"unexpected key count: {data}")
    for key, (_, _, size) in zip(data["keys"], INPUTS, strict=True):
        if key["bytes"] != size or key["ttl_ms"] != -1:
            raise ValueError(f"unexpected input: {key}")


def emit(record_type, **fields):
    print(json.dumps({"record": record_type, **fields}, sort_keys=True), flush=True)


def server_id(command):
    server = info(command, b"server")
    return {name: server[name] for name in ("redis_version", "run_id", "os", "arch_bits")}


def status(command):
    names = (
        b"save", b"appendonly", b"io-threads", b"io-threads-do-reads",
        b"maxmemory", b"maxmemory-policy", b"latency-tracking", b"slowlog-log-slower-than",
    )
    config = pairs(command(b"CONFIG", b"GET", *names))
    emit("status", server=server_id(command), python=platform.python_version(),
         machine=platform.machine(), kernel=platform.release(), dataset=dataset(command),
         config={key.decode(): value.decode() for key, value in config.items()})


def seed(command):
    if command(b"DBSIZE") != command(b"EXISTS", *KEYS):
        raise ValueError("the Redis instance contains keys outside this experiment")
    entries = [part for key, marker, size in INPUTS for part in (key, marker * size)]
    if command(b"MSET", *entries) != b"OK":
        raise ValueError("Redis did not confirm MSET")
    data = dataset(command)
    ensure_input(data)
    emit("seed", server=server_id(command), dataset=data)


def reset(command):
    removed = command(b"DEL", *KEYS)
    emit("reset", removed=removed, server=server_id(command), dataset=dataset(command))


async def get_reply(reader, writer, query, size):
    async with asyncio.timeout(IO_TIMEOUT):
        writer.write(query)
        await writer.drain()
        header = await reader.readline()
        if header.startswith(b"-"):
            raise RedisError(header.decode(errors="replace").strip())
        if header != b"$%d\r\n" % size:
            raise ValueError(f"unexpected bulk header: {header[:100]!r}")
        payload = await reader.readexactly(size + 2)
        if payload[-2:] != b"\r\n":
            raise ValueError("incomplete bulk terminator")
    return len(payload) - 2


async def stream_slots(conn, query, size, start, seconds, rate, lane, lanes):
    reader, writer = conn
    complete = []
    missed_busy = missed_late = sent = response_bytes = 0
    errors = []
    previous_done = 0
    slots = range(lane, seconds * rate, lanes)
    deadline = start + seconds * NS_PER_SECOND
    for slot in slots:
        due = start + slot * NS_PER_SECOND // rate
        expires = min(deadline, start + (slot + lanes) * NS_PER_SECOND // rate)
        if previous_done >= due:
            missed_busy += 1
            continue
        remaining = due - time.monotonic_ns()
        while remaining > 0:
            await asyncio.sleep(remaining / NS_PER_SECOND)
            remaining = due - time.monotonic_ns()
        before_send = time.monotonic_ns()
        if before_send >= expires:
            missed_late += 1
            continue
        sent += 1
        try:
            response_bytes += await get_reply(reader, writer, query, size)
        except (RedisError, OSError, ValueError, EOFError) as exc:
            errors.append(f"{type(exc).__name__}: {exc}")
            break
        previous_done = time.monotonic_ns()
        complete.append((before_send - due, previous_done - before_send, previous_done - due))
    return {
        "planned": len(slots),
        "sent": sent,
        "missed_busy": missed_busy,
        "missed_late": missed_late,
        "response_bytes": response_bytes,
        "errors": errors,
        "samples": complete,
    }


def nearest_rank(values, fraction):
    return values[math.ceil(len(values) * fraction) - 1]


def percentiles(values):
    if not values:
        return None
    ordered = sorted(values)
    return {
        f"p{label}": nearest_rank(ordered, fraction) / 1_000
        for label, fraction in (("50", 0.50), ("95", 0.95), ("99", 0.99))
    }


def summarize(lanes, seconds):
    samples = [sample for lane in lanes for sample in lane["samples"]]
    record = {
        key: sum(lane[key] for lane in lanes)
        for key in ("planned", "sent", "missed_busy", "missed_late", "response_bytes")
    }
    record["errors"] = [error for lane in lanes for error in lane["errors"]]
    record["not_attempted_after_error"] = record["planned"] - sum(
        record[name] for name in ("sent", "missed_busy", "missed_late")
    )
    record["success"] = len(samples)
    record["success_per_s"] = len(samples) / seconds
    for index, name in enumerate(("dispatch_us", "rtt_us", "scheduled_to_reply_us")):
        record[name] = percentiles([sample[index] for sample in samples])
    return record


async def worker(role):
    lanes = 1 if role == "probe" else 4
    connections = []
    try:
        for _ in range(lanes):
            connections.append(await asyncio.wait_for(asyncio.open_connection(HOST, PORT), IO_TIMEOUT))
        print("ready", flush=True)
        for line in sys.stdin:
            start, seconds, rate, group = json.loads(line)
            target = PROBE if role == "probe" else GROUPS[group]
            if target is None:
                print(json.dumps(summarize([], seconds)), flush=True)
                continue
            key, _, size = target
            query = encode(b"GET", key)
            output = await asyncio.gather(*(
                stream_slots(conn, query, size, start, seconds, rate, lane, lanes)
                for lane, conn in enumerate(connections)
            ))
            result = summarize(output, seconds)
            print(json.dumps(result), flush=True)
            if result["errors"]:
                return
    finally:
        for _, writer in connections:
            writer.close()
        for _, writer in connections:
            await writer.wait_closed()


@contextmanager
def worker_process(role):
    with subprocess.Popen(
        [sys.executable, __file__, "worker", role], stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, text=True,
    ) as process:
        try:
            if process.stdout.readline().strip() != "ready":
                raise RuntimeError(f"{role} process did not become ready")
            yield process
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=IO_TIMEOUT + SAMPLE_SECONDS + 1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def phase(workers, group, load_rate, seconds):
    start = time.monotonic_ns() + 100_000_000
    for role, process in workers.items():
        rate = PROBE_RATE if role == "probe" else load_rate
        process.stdin.write(json.dumps([start, seconds, rate, group]) + "\n")
        process.stdin.flush()
    results = {}
    for role, process in workers.items():
        line = process.stdout.readline()
        if not line:
            raise RuntimeError(f"{role} process did not return a phase result")
        results[role] = json.loads(line)
    remaining = start + seconds * NS_PER_SECOND - time.monotonic_ns()
    if remaining > 0:
        time.sleep(remaining / NS_PER_SECOND)
    return results


def cpu_stat():
    path = Path("/sys/fs/cgroup/cpu.stat")
    if not path.is_file():
        return None
    return {key: int(value) for key, value in (line.split() for line in path.read_text().splitlines())}


def snapshot(command):
    stats = info(command, b"stats")
    cpu = info(command, b"cpu")
    commandstats = info(command, b"commandstats")
    raw_get = commandstats.get("cmdstat_get", "")
    get_stats = {key: value for key, value in (entry.split("=") for entry in raw_get.split(",") if entry)}
    raw_hist = pairs(command(b"LATENCY", b"HISTOGRAM", b"GET"))
    hist = pairs(raw_hist[b"get"]) if b"get" in raw_hist else {}
    return {
        "get_commandstats": get_stats,
        "histogram_calls": hist.get(b"calls", 0),
        "histogram_usec": dict(pairs(hist.get(b"histogram_usec", []))),
        "net_output_bytes": int(stats["total_net_output_bytes"]),
        "cpu_user_seconds": float(cpu["used_cpu_user"]),
        "cpu_sys_seconds": float(cpu["used_cpu_sys"]),
        "client_cgroup_cpu": cpu_stat(),
    }


def execution_metrics(before, after):
    counts = {}
    previous = current = 0
    before_hist = before["histogram_usec"]
    after_hist = after["histogram_usec"]
    for upper in sorted(before_hist.keys() | after_hist.keys()):
        previous = before_hist.get(upper, previous)
        current = after_hist.get(upper, current)
        counts[upper] = current - previous
    calls = int(after["get_commandstats"].get("calls", 0)) - int(before["get_commandstats"].get("calls", 0))
    usec = int(after["get_commandstats"].get("usec", 0)) - int(before["get_commandstats"].get("usec", 0))
    hist_calls = after["histogram_calls"] - before["histogram_calls"]
    p99_upper = next((upper for upper, count in counts.items() if count >= math.ceil(hist_calls * .99)), None)
    return {
        "calls": calls,
        "total_usec": usec,
        "mean_usec": usec / calls if calls else None,
        "histogram_calls": hist_calls,
        "histogram_usec": counts,
        "histogram_p99_upper_usec": p99_upper if hist_calls else None,
        "net_output_bytes": after["net_output_bytes"] - before["net_output_bytes"],
        "cpu_user_seconds": after["cpu_user_seconds"] - before["cpu_user_seconds"],
        "cpu_sys_seconds": after["cpu_sys_seconds"] - before["cpu_sys_seconds"],
    }


def valid_window(clients, server, group):
    target = GROUPS[group]
    load_size = target[2] if target else 0
    for name, size in (("probe", PROBE[2]), ("load", load_size)):
        result = clients[name]
        if result["errors"] or result["success"] * 100 < result["planned"] * 99:
            return False
        if result["response_bytes"] != result["success"] * size:
            return False
    success = sum(result["success"] for result in clients.values())
    return server["calls"] == server["histogram_calls"] == success


def compare_pair(small, large):
    clients_compatible = all(
        abs(small["clients"][role]["success"] - large["clients"][role]["success"]) * 100
        <= small["clients"][role]["planned"]
        for role in ("probe", "load")
    )
    valid = small["valid"] and large["valid"] and clients_compatible
    small_rtt = small["clients"]["probe"]["rtt_us"]
    large_rtt = large["clients"]["probe"]["rtt_us"]
    delta = ratio = None
    if small_rtt and large_rtt:
        delta = large_rtt["p99"] - small_rtt["p99"]
        ratio = large_rtt["p99"] / small_rtt["p99"]
    return {
        "small_window": small["window"],
        "large_window": large["window"],
        "valid": valid,
        "probe_p99_delta_us": delta,
        "probe_p99_ratio": ratio,
        "probe_tail_higher": bool(valid and delta >= 100 and ratio >= 1.5),
    }


def benchmark(command, load_rate):
    ensure_input(dataset(command))
    status(command)
    emit("parameters", load_rate=load_rate, probe_rate=PROBE_RATE, warmup_seconds=WARMUP_SECONDS,
         sample_seconds=SAMPLE_SECONDS, timeout_seconds=IO_TIMEOUT, order=ORDER)
    windows = []
    with ExitStack() as resources:
        workers = {role: resources.enter_context(worker_process(role)) for role in ("probe", "load")}
        for group in ORDER:
            warmup = phase(workers, group, load_rate, WARMUP_SECONDS)
            emit("warmup", window=len(windows) + 1, group=group, clients=warmup)
            if any(result["errors"] for result in warmup.values()):
                return 2
            before = snapshot(command)
            clients = phase(workers, group, load_rate, SAMPLE_SECONDS)
            after = snapshot(command)
            server = execution_metrics(before, after)
            window = {
                "window": len(windows) + 1, "group": group, "clients": clients,
                "server": server, "valid": valid_window(clients, server, group),
            }
            emit("window", **window, snapshots={"before": before, "after": after})
            windows.append(window)
            if any(result["errors"] for result in clients.values()):
                return 2
    comparisons = [compare_pair(windows[1], windows[2]), compare_pair(windows[4], windows[3])]
    valid = all(window["valid"] for window in windows) and all(pair["valid"] for pair in comparisons)
    emit("comparison", valid=valid, pairs=comparisons,
         probe_tail_higher=valid and all(pair["probe_tail_higher"] for pair in comparisons))
    return 0 if valid else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("ping", "status", "seed", "reset", "run", "worker"))
    parser.add_argument("argument", nargs="?")
    args = parser.parse_args()
    if args.action == "worker":
        asyncio.run(worker(args.argument))
        return 0
    with control() as command:
        if args.action == "ping":
            if command(b"PING") != b"PONG":
                raise ValueError("Redis readiness probe did not return PONG")
            emit("ping", reply="PONG", server=server_id(command), python=platform.python_version())
        elif args.action == "status":
            status(command)
        elif args.action == "seed":
            seed(command)
        elif args.action == "reset":
            reset(command)
        else:
            return benchmark(command, int(args.argument))
    return 0


if __name__ == "__main__":
    sys.exit(main())
