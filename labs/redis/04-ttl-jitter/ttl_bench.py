"""Compare one wave of identical versus staggered Redis key expiration."""
import argparse
import asyncio
from contextlib import AsyncExitStack
from hashlib import sha256
from pathlib import Path
import random

import bench as reuse
from bench import (
    INFLIGHT_LIMIT, ORIGIN_SERVICE, ORIGIN_SLOTS, ORIGIN_TIMEOUT, ORIGIN_WAITING,
    POOL_SIZE, RATE, VALUE, Origin, Redis, RedisError, Sample, emit, handle,
    snapshot, status, summary,
)

SEED = 20261203
KEY_COUNT = 512
KEYS = tuple(f"r04:{index:04d}" for index in range(KEY_COUNT))
SECONDS = 14
PLANNED = RATE * SECONDS
MEAN_EXPIRY_MS = 6000
SPREAD_MS = 3000
START_LEAD_MS = 2000
CONDITIONS = ("simultaneous", "staggered")
CONFIG = {"save": "", "appendonly": "no", "maxmemory": "0", "maxmemory-policy": "noeviction"}


def require(condition, explanation):
    if not condition:
        raise RedisError(explanation)


def digest(lines):
    return sha256("".join(f"{line}\n" for line in lines).encode()).hexdigest()


def inputs():
    rng = random.Random(SEED)
    order = list(KEYS)
    rng.shuffle(order)
    requests = [order[slot % KEY_COUNT] for slot in range(PLANNED)]
    positive = [round(index * SPREAD_MS / (KEY_COUNT // 2)) for index in range(1, KEY_COUNT // 2 + 1)]
    offsets = [-offset for offset in positive] + positive
    rng.shuffle(offsets)
    return requests, dict(zip(KEYS, offsets, strict=True))


async def validate_config(redis):
    state = await status(redis)
    require(all(state["config"][key] == value for key, value in CONFIG.items()),
            f"unexpected Redis configuration: {state['config']}")
    return state


async def clear(redis):
    await redis.command("FLUSHDB", "SYNC")
    await redis.command("CONFIG", "RESETSTAT")
    state = await validate_config(redis)
    require(state["dbsize"] == 0, "reset did not empty DB0")
    return state


async def seed(redis):
    require(await redis.command("DBSIZE") == 0, "seed requires empty DB0")
    for key in KEYS:
        require(await redis.command("SET", key, VALUE) == b"OK", f"could not seed {key}")
    state = await validate_config(redis)
    require(state["dbsize"] == KEY_COUNT, "wrong seeded key count")
    emit("seed", key_count=KEY_COUNT, value_bytes=len(VALUE), **state)


async def server_time_us(redis):
    seconds, micros = await redis.command("TIME")
    return int(seconds) * 1_000_000 + int(micros)


async def assign_expiry(redis, condition, offsets):
    clock = asyncio.get_running_loop().time
    before = clock()
    server_us = await server_time_us(redis)
    after = clock()
    anchor_ms = server_us // 1000 + START_LEAD_MS
    start = (before + after) / 2 + (anchor_ms * 1000 - server_us) / 1_000_000

    deadlines = {}
    for key in KEYS:
        offset = offsets[key] if condition == "staggered" else 0
        deadline = anchor_ms + MEAN_EXPIRY_MS + offset
        require(await redis.command("PEXPIREAT", key, str(deadline)) == 1,
                f"could not set expiration for {key}")
        deadlines[key] = deadline
    for key, deadline in deadlines.items():
        require(await redis.command("PEXPIRETIME", key) == deadline,
                f"expiration mismatch for {key}")
    checked_us = await server_time_us(redis)
    require(clock() < start and checked_us < anchor_ms * 1000,
            "expiry setup must finish before the reference start")

    relative_ms = [epoch - anchor_ms for epoch in deadlines.values()]
    require(sum(relative_ms) == KEY_COUNT * MEAN_EXPIRY_MS, "wrong mean deadline")
    emit("expiry_mapping", condition=condition, anchor_epoch_ms=anchor_ms,
         anchor_monotonic_s=start, time_round_trip_ms=round((after - before) * 1000, 3),
         check_epoch_us=checked_us, expiry_min_ms=min(relative_ms), expiry_max_ms=max(relative_ms),
         expiry_mean_ms=sum(relative_ms) / KEY_COUNT,
         unique_deadlines=len(set(relative_ms)),
         relative_mapping_sha256=digest(f"{key},{deadlines[key] - anchor_ms}" for key in KEYS))
    return start


async def replay(pool, requests, start):
    clock = asyncio.get_running_loop().time
    origin = Origin()
    active = set()
    samples = []
    async with asyncio.TaskGroup() as tasks:
        for slot, key in enumerate(requests):
            due = start + slot / RATE
            while (remaining := due - clock()) > 0:
                await asyncio.sleep(remaining)
            if len(active) >= INFLIGHT_LIMIT:
                continue
            sample = Sample(slot, "expiry", due, clock())
            samples.append(sample)
            task = tasks.create_task(handle(pool, origin, sample, key))
            active.add(task)
            task.add_done_callback(active.discard)
    return samples


async def refill_check(redis):
    refilled = await redis.command("MGET", *KEYS)
    permanent = 0
    for key in KEYS:
        permanent += await redis.command("PTTL", key) == -1
    return sum(value == VALUE for value in refilled), permanent


def validate(metrics, counters, key_count, refill_values, permanent):
    checks = (
        (metrics["dispatched"] >= 0.99 * PLANNED, "dispatched below 99%"),
        (metrics["terminal"] == metrics["dispatched"], "missing request terminal state"),
        (metrics["redis_read_errors"] == metrics["redis_write_errors"] == 0, "Redis read/write errors"),
        (metrics["hit"] == counters["keyspace_hits"] and metrics["miss"] == counters["keyspace_misses"],
         "INFO hit/miss mismatch"),
        (metrics["miss"] == metrics["source_attempts"] ==
         metrics["source_ok"] + metrics["source_rejected"] + metrics["source_timeout"],
         "origin counts do not reconcile"),
        (metrics["hit"] + metrics["source_ok"] == metrics["application_ok"] and
         metrics["source_rejected"] + metrics["source_timeout"] == metrics["application_failed"],
         "application outcomes do not reconcile"),
        (counters["expired_keys"] == KEY_COUNT and counters["evicted_keys"] == 0,
         "expected 512 expirations without eviction"),
        (key_count == refill_values == permanent == KEY_COUNT, "refill key count, value or TTL mismatch"),
    )
    return [description for passed, description in checks if not passed]


async def arm(redis, pool, condition, requests, offsets):
    require(await redis.command("DBSIZE") == KEY_COUNT, "experiment needs all seeded keys")
    start = await assign_expiry(redis, condition, offsets)
    before = await snapshot(redis)
    samples = await replay(pool, requests, start)
    after = await snapshot(redis)
    counters = {key: after[key] - before[key] for key in (
        "keyspace_hits", "keyspace_misses", "expired_keys", "evicted_keys",
    )}
    metrics = summary(samples, start, PLANNED, SECONDS)
    arrivals = metrics["source_attempts_by_second"]
    refill_values, permanent = await refill_check(redis)
    for second in range(SECONDS):
        selected = [sample for sample in samples if sample.slot // RATE == second]
        per_second = summary(selected, start, RATE, 1)
        emit("second", condition=condition, second=second,
             source_arrivals=arrivals.get(second, 0), planned=per_second["planned"],
             dispatched=per_second["dispatched"], hit=per_second["hit"], miss=per_second["miss"],
             application_failed=per_second["application_failed"],
             application_success_ms=per_second["application_success_ms"],
             dispatch_delay_ms=per_second["dispatch_delay_ms"])

    problems = validate(metrics, counters, after["dbsize"], refill_values, permanent)
    if sum(arrivals.get(second, 0) for second in range(SECONDS)) != metrics["source_attempts"]:
        problems.append("origin arrivals outside the shared 14-second window")
    emit("arm", condition=condition, request_sha256=digest(requests), **metrics,
         redis_delta=counters, redis_after=after, refilled_values=refill_values,
         permanent_keys=permanent, valid=not problems, problems=problems)
    return metrics["source_peak_qps"], not problems


async def run(redis, reverse):
    requests, offsets = inputs()
    order = CONDITIONS[::-1] if reverse else CONDITIONS
    state = await validate_config(redis)
    emit("run", seed=SEED, order=order, run_id=state["run_id"], request_sha256=digest(requests),
         dependency_sha256=sha256(Path(reuse.__file__).read_bytes()).hexdigest(),
         offered_rps=RATE, planned=PLANNED, observation_s=SECONDS, pool_size=POOL_SIZE,
         source_slots=ORIGIN_SLOTS, source_waiting_limit=ORIGIN_WAITING,
         source_service_s=ORIGIN_SERVICE, source_timeout_s=ORIGIN_TIMEOUT, inflight_limit=INFLIGHT_LIMIT)
    peaks, validity = {}, []
    async with AsyncExitStack() as stack:
        pool = asyncio.Queue()
        for _ in range(POOL_SIZE):
            pool.put_nowait(await stack.enter_async_context(Redis()))
        for index, condition in enumerate(order):
            if index:
                await clear(redis)
                await seed(redis)
            peak, valid = await arm(redis, pool, condition, requests, offsets)
            peaks[condition] = peak
            validity.append(valid)
    ratio = peaks["staggered"] / peaks["simultaneous"] if peaks["simultaneous"] else None
    valid_pair = all(validity)
    emit("comparison", valid=valid_pair, origin_peak_qps=peaks,
         peak_ratio=round(ratio, 6) if ratio is not None else None,
         meets_70_percent=ratio <= 0.7 if ratio is not None and valid_pair else None)
    return 0 if valid_pair else 1


async def main(args):
    async with Redis() as redis:
        if args.action == "ping":
            reply = await redis.command("PING")
            emit("ping", reply=reply.decode())
            return 0 if reply == b"PONG" else 1
        if args.action == "seed":
            await seed(redis)
        if args.action == "reset":
            emit("reset", **(await clear(redis)))
        if args.action == "status":
            emit("status", **(await validate_config(redis)))
        if args.action == "run":
            return await run(redis, args.order == "reverse")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("ping", "seed", "reset", "status", "run"))
    parser.add_argument("order", nargs="?", choices=("reverse",))
    raise SystemExit(asyncio.run(main(parser.parse_args())))
