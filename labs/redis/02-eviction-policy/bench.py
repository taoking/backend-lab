import argparse
import asyncio
from collections import Counter
from contextlib import AsyncExitStack
from dataclasses import dataclass
from hashlib import sha256
import json
import math
import platform
import random

HOST, PORT = "redis", 6379
RATE = 500
SEED = 20261201
VALUE = b"x" * 4096
HOT_KEYS, COLD_KEYS = 400, 4096
ORIGIN_SLOTS, ORIGIN_WAITING = 4, 64
ORIGIN_SERVICE, ORIGIN_TIMEOUT = 0.010, 0.160
POOL_SIZE = 16
INFLIGHT_LIMIT = 256
POLICIES = ("allkeys-lru", "allkeys-lfu")
BASE_CONFIG = {
    "maxmemory": "4194304",
    "maxmemory-samples": "5",
    "lfu-log-factor": "10",
    "lfu-decay-time": "1",
    "save": "",
    "appendonly": "no",
}
SCENARIOS = {
    "stable": (("warm", 10), ("steady", 10)),
    "scan": (("warm", 10), ("scan", 8), ("recovery", 12)),
    "shift": (("warm", 10), ("shift", 20)),
}


def emit(record, **fields):
    print(json.dumps({"record": record, **fields}, sort_keys=True), flush=True)


class RedisError(Exception):
    pass


class Redis:
    """Only the RESP2 reply types used by this experiment."""

    def __init__(self):
        self.writer = None

    async def __aenter__(self):
        self.reader, self.writer = await asyncio.wait_for(
            asyncio.open_connection(HOST, PORT), timeout=2,
        )
        return self

    async def __aexit__(self, *_):
        self.writer.close()
        await self.writer.wait_closed()

    async def reply(self):
        line = await self.reader.readuntil(b"\r\n")
        kind, value = line[:1], line[1:-2]
        if kind == b"+":
            return value
        if kind == b"-":
            raise RedisError(value.decode(errors="replace"))
        if kind == b":":
            return int(value)
        if kind == b"$":
            size = int(value)
            if size == -1:
                return None
            data = await self.reader.readexactly(size + 2)
            if data[-2:] == b"\r\n":
                return data[:-2]
        if kind == b"*":
            return [await self.reply() for _ in range(int(value))]
        raise RedisError(f"wrong RESP reply: {line[:80]!r}")

    async def command(self, *parts):
        args = [part.encode() if isinstance(part, str) else part for part in parts]
        request = b"*%d\r\n" % len(args) + b"".join(
            b"$%d\r\n" % len(part) + part + b"\r\n" for part in args
        )
        async with asyncio.timeout(2):
            self.writer.write(request)
            await self.writer.drain()
            return await self.reply()


def key(group, i):
    return f"r02:{group}:{i:06d}"


def trace(phases):
    rng = random.Random(SEED)
    requests = []
    for phase, seconds in phases:
        count = seconds * RATE
        special_pct = 65 if phase == "scan" else 90
        special_count = count * special_pct // 100
        special_requests = [True] * special_count + [False] * (count - special_count)
        rng.shuffle(special_requests)
        scan_index = 0
        for special in special_requests:
            if phase == "scan" and special:
                requests.append((phase, key("s", scan_index)))
                scan_index += 1
            elif phase == "scan" or special:
                group = "b" if phase == "shift" else "a"
                requests.append((phase, key(group, rng.randrange(HOT_KEYS))))
            else:
                requests.append((phase, key("c", rng.randrange(COLD_KEYS))))
    return requests


def digest(requests):
    data = "".join(f"{phase},{name}\n" for phase, name in requests)
    return sha256(data.encode()).hexdigest()


async def info(redis, section):
    raw = await redis.command("INFO", section)
    return dict(line.split(":", 1) for line in raw.decode().splitlines() if ":" in line)


async def snapshot(redis):
    stats = await info(redis, "stats")
    memory = await info(redis, "memory")
    return {
        **{field: int(stats[field]) for field in (
            "keyspace_hits", "keyspace_misses", "evicted_keys", "expired_keys",
        )},
        "used_memory": int(memory["used_memory"]),
        "dbsize": await redis.command("DBSIZE"),
    }


async def status(redis):
    server = await info(redis, "server")
    raw = await redis.command("CONFIG", "GET", *BASE_CONFIG, "maxmemory-policy")
    config = dict(zip(
        (k.decode() for k in raw[::2]),
        (v.decode() for v in raw[1::2]),
        strict=True,
    ))
    return {
        "run_id": server["run_id"], "redis": server["redis_version"],
        "python": platform.python_version(), "machine": platform.machine(),
        "kernel": platform.release(), "config": config, **(await snapshot(redis)),
    }


async def reset(redis):
    await redis.command("FLUSHDB", "SYNC")
    await redis.command("CONFIG", "RESETSTAT")
    state = await status(redis)
    if state["dbsize"] != 0:
        raise RedisError(f"reset did not empty DB0: {state}")
    return state


async def prepare(redis, policy):
    await reset(redis)
    for field, value in {**BASE_CONFIG, "maxmemory-policy": policy}.items():
        await redis.command("CONFIG", "SET", field, value)
    state = await status(redis)
    if state["config"] != {**BASE_CONFIG, "maxmemory-policy": policy}:
        raise RedisError(f"unexpected configuration: {state}")
    return state


async def seed(redis):
    if await redis.command("DBSIZE") != 0:
        raise RedisError("seed needs empty DB0; run reset first")
    try:
        for policy in POLICIES:
            await prepare(redis, policy)
            populations = [[key(group, i) for i in range(HOT_KEYS)] for group in ("a", "b")]
            for label, names in zip(("single-hotset", "two-hotsets"), populations, strict=True):
                for name in names:
                    await redis.command("SET", name, VALUE)
                state = await snapshot(redis)
                a_present = await redis.command("EXISTS", *populations[0])
                emit("capacity", policy=policy, population=label, a_present=a_present, **state)
                if label == "single-hotset" and (a_present != HOT_KEYS or state["evicted_keys"] != 0):
                    raise RedisError("one hot set did not fit")
                if label == "two-hotsets" and (state["dbsize"] >= 2 * HOT_KEYS or state["evicted_keys"] == 0):
                    raise RedisError("two hot sets did not trigger eviction")
        for scenario, phases in SCENARIOS.items():
            requests = trace(phases)
            emit("trace", scenario=scenario, seed=SEED, planned=len(requests),
                 phases=phases, sha256=digest(requests))
    finally:
        emit("seed_empty", **(await reset(redis)))


@dataclass
class Sample:
    slot: int
    phase: str
    due: float
    dispatched_at: float
    terminal_at: float = 0.0
    cache: str = "error"
    outcome: str = "redis_read_error"
    source_outcome: str | None = None
    source_entered: float | None = None
    source_started: float | None = None
    queue_depth: int = 0


class Origin:
    """Simulated data source with bounded concurrency and FIFO waiting."""

    def __init__(self):
        self.slots = asyncio.BoundedSemaphore(ORIGIN_SLOTS)
        self.waiting = 0

    async def fetch(self, sample):
        clock = asyncio.get_running_loop().time
        sample.source_entered = clock()
        queued = self.slots.locked()
        if queued and self.waiting >= ORIGIN_WAITING:
            sample.queue_depth = self.waiting
            return "rejected"
        if queued:
            self.waiting += 1
        sample.queue_depth = self.waiting

        try:
            async with asyncio.timeout_at(sample.source_entered + ORIGIN_TIMEOUT):
                try:
                    await self.slots.acquire()
                finally:
                    if queued:
                        self.waiting -= 1
                try:
                    sample.source_started = clock()
                    await asyncio.sleep(ORIGIN_SERVICE)
                finally:
                    self.slots.release()
        except TimeoutError:
            return "timeout"
        return "ok"


async def redis_call(pool, *parts):
    connection = await pool.get()
    try:
        result = await connection.command(*parts)
    except (OSError, TimeoutError, EOFError):
        # TaskGroup stops the trace. A partial reply makes this connection unsafe to reuse.
        raise
    except RedisError:
        pool.put_nowait(connection)
        raise
    else:
        pool.put_nowait(connection)
        return result


async def handle(pool, origin, sample, name):
    clock = asyncio.get_running_loop().time
    try:
        try:
            value = await redis_call(pool, "GET", name)
            if value is not None and value != VALUE:
                raise RedisError(f"unexpected cached value for {name}")
        except RedisError as error:
            emit("redis_error", action="GET", key=name, error=str(error))
            return

        sample.cache = "hit" if value is not None else "miss"
        if value is None:
            sample.source_outcome = await origin.fetch(sample)
            if sample.source_outcome != "ok":
                sample.outcome = "source_" + sample.source_outcome
                return
            sample.outcome = "redis_write_error"
            try:
                if await redis_call(pool, "SET", name, VALUE) != b"OK":
                    raise RedisError("SET did not confirm cache write")
            except RedisError as error:
                emit("redis_error", action="SET", key=name, error=str(error))
                return
        sample.outcome = "ok"
    finally:
        sample.terminal_at = clock()


async def replay(pool, origin, requests):
    clock = asyncio.get_running_loop().time
    start = clock()
    active = set()
    results = []
    async with asyncio.TaskGroup() as tasks:
        for slot, (phase, name) in enumerate(requests):
            due = start + slot / RATE
            while (remaining := due - clock()) > 0:
                await asyncio.sleep(remaining)
            if len(active) >= INFLIGHT_LIMIT:
                continue
            sample = Sample(slot, phase, due, clock())
            results.append(sample)
            task = tasks.create_task(handle(pool, origin, sample, name))
            active.add(task)
            task.add_done_callback(active.discard)
    return start, results


def milliseconds(values):
    ordered = sorted(values)
    if not ordered:
        return {}
    return {
        label: round(1_000 * ordered[math.ceil(q * len(ordered)) - 1], 3)
        for label, q in (("p50", 0.50), ("p95", 0.95), ("p99", 0.99), ("max", 1.0))
    }


def faults_and_counts(samples):
    caches = Counter(s.cache for s in samples)
    outcomes = Counter(s.outcome for s in samples)
    sources = Counter(s.source_outcome for s in samples if s.source_entered is not None)
    return caches, outcomes, sources


def summary(samples, start, planned, seconds):
    caches, outcomes, sources = faults_and_counts(samples)
    seconds_with_arrivals = Counter(
        int(s.source_entered - start) for s in samples if s.source_entered is not None
    )
    successful = outcomes["ok"]
    hit, miss = caches["hit"], caches["miss"]
    return {
        "planned": planned, "dispatched": len(samples), "dispatch_rate": len(samples) / seconds,
        "terminal": sum(s.terminal_at > 0 for s in samples),
        "hit": hit, "miss": miss, "redis_read_errors": caches["error"],
        "redis_write_errors": outcomes["redis_write_error"],
        "hit_pct": round(100 * hit / (hit + miss), 3) if hit + miss else None,
        "source_attempts": sources.total(),
        "source_qps": round(sources.total() / seconds, 3),
        "source_per_1000": round(1000 * sources.total() / len(samples), 3) if samples else None,
        "source_started": sum(s.source_started is not None for s in samples),
        "source_ok": sources["ok"], "source_rejected": sources["rejected"],
        "source_timeout": sources["timeout"],
        "source_attempts_by_second": dict(seconds_with_arrivals),
        "source_peak_qps": max(seconds_with_arrivals.values(), default=0),
        "source_queue_max": max((s.queue_depth for s in samples), default=0),
        "source_wait_ms": milliseconds(
            s.source_started - s.source_entered for s in samples if s.source_started is not None
        ),
        "source_timeout_before_service": sum(
            s.source_outcome == "timeout" and s.source_started is None for s in samples
        ),
        "application_ok": successful,
        "application_failed": len(samples) - successful,
        "application_failure_pct": round(100 * (len(samples) - successful) / len(samples), 3)
        if samples else None,
        "application_success_ms": milliseconds(
            s.terminal_at - s.due for s in samples if s.outcome == "ok"
        ),
        "dispatch_delay_ms": milliseconds(s.dispatched_at - s.due for s in samples),
    }


def validate(samples, planned, counters):
    hit, miss = counters["keyspace_hits"], counters["keyspace_misses"]
    caches, outcomes, sources = faults_and_counts(samples)
    problems = []
    if len(samples) < 0.99 * planned:
        problems.append("dispatched below 99%")
    if any(not s.terminal_at for s in samples):
        problems.append("missing request terminal state")
    if caches["error"] or outcomes["redis_write_error"]:
        problems.append("Redis read/write errors")
    if (hit, miss) != (caches["hit"], caches["miss"]):
        problems.append("INFO hit/miss mismatch")
    if miss != sources.total() or outcomes["ok"] != hit + sources["ok"]:
        problems.append("origin and application counts do not reconcile")
    if counters["evicted_keys"] <= 0 or counters["expired_keys"] != 0:
        problems.append("expected eviction without expiration")
    return problems


async def arm(redis, pool, scenario, phases, policy, requests):
    state = await prepare(redis, policy)
    emit("arm_start", scenario=scenario, policy=policy, trace_sha256=digest(requests),
         pool_size=POOL_SIZE, inflight_limit=INFLIGHT_LIMIT,
         source_slots=ORIGIN_SLOTS, source_waiting_limit=ORIGIN_WAITING,
         source_service_s=ORIGIN_SERVICE, source_timeout_s=ORIGIN_TIMEOUT, **state)
    start, samples = await replay(pool, Origin(), requests)
    after = await snapshot(redis)
    counters = {
        field: after[field] - state[field]
        for field in ("keyspace_hits", "keyspace_misses", "evicted_keys", "expired_keys")
    }
    for phase, seconds in phases:
        selected = [sample for sample in samples if sample.phase == phase]
        emit("phase", scenario=scenario, policy=policy, phase=phase,
             **summary(selected, start, seconds * RATE, seconds))
        if phase == "shift":
            shift_slot = RATE * phases[0][1]
            for offset in range(0, seconds, 5):
                first = shift_slot + RATE * offset
                subset = [s for s in selected if first <= s.slot < first + RATE * 5]
                emit("shift_5s", policy=policy, offset_s=offset,
                     **summary(subset, start, 5 * RATE, 5))
    problems = validate(samples, len(requests), counters)
    emit("arm_end", scenario=scenario, policy=policy, valid=not problems, problems=problems,
         run_id=state["run_id"], redis_delta=counters, redis_after=after,
         **summary(samples, start, len(requests), sum(seconds for _, seconds in phases)))
    return not problems


async def run(redis, reverse):
    if await redis.command("DBSIZE") != 0:
        raise RedisError("run needs empty DB0; run reset and seed first")
    valid = []
    async with AsyncExitStack() as stack:
        pool = asyncio.Queue()
        for _ in range(POOL_SIZE):
            pool.put_nowait(await stack.enter_async_context(Redis()))
        policies = POLICIES[::-1] if reverse else POLICIES
        for scenario, phases in SCENARIOS.items():
            requests = trace(phases)
            for policy in policies:
                valid.append(await arm(redis, pool, scenario, phases, policy, requests))
    return 0 if all(valid) else 1


async def main(args):
    async with Redis() as redis:
        if args.action == "ping":
            reply = await redis.command("PING")
            emit("ping", reply=reply.decode())
            return 0 if reply == b"PONG" else 1
        if args.action == "seed":
            await seed(redis)
        if args.action == "reset":
            emit("reset", **(await reset(redis)))
        if args.action == "status":
            emit("status", **(await status(redis)))
        if args.action == "run":
            return await run(redis, args.order == "reverse")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("ping", "seed", "reset", "status", "run"))
    parser.add_argument("order", nargs="?", choices=("reverse",))
    raise SystemExit(asyncio.run(main(parser.parse_args())))
