"""Read the archived run and check it against full stdout before reset/down."""
from collections import Counter
from decimal import Decimal
from pathlib import Path
import shlex
import sys

COLLECTOR_OPTIONS = {
    "g1": ["-XX:+UseG1GC"],
    "parallel": ["-XX:+UseParallelGC"],
    "zgc": ["-XX:+UseZGC", "-XX:+ZGenerational"],
}
JDK = "/Library/Java/JavaVirtualMachines/temurin-21.jdk/Contents/Home/bin/java"
LOG = "-Xlog:gc=debug,gc+init=info,gc+phases=info:stdout:uptime,level,tags"
WORKLOAD = dict(seed=73, workers=4, payload_bytes=4096, long_slots=8192, short_slots=64,
                keep_every=64, allocs_per_batch=4096, warmup_batches_per_worker=128,
                measured_batches_per_worker=256)
MASK = 2**64 - 1


def fields(line):
    return dict(item.split("=", 1) for item in line.split()[1:])


def one(lines, prefix):
    row, = [line for line in lines if line.startswith(prefix)]
    return row


def window(lines):
    start = lines.index(one(lines, "WINDOW start "))
    end = lines.index(one(lines, "WINDOW end "))
    assert start < end
    return lines[start], lines[start + 1:end], lines[end]


def kind(line, collector):
    if not line.startswith("["):
        return None, None
    _, _, tag, event = line.split("]", 3)
    tag, event = tag[1:].strip(), event.lstrip()
    if tag == "gc" and event.startswith("Allocation Stall "):
        return "stall", None
    first, _, label = event.partition(" ")
    if not first.startswith("GC("):
        return None, None
    if tag == "gc" and label.startswith(("Minor Collection ", "Major Collection ")) and "->" in label:
        return "cycle", None
    if tag == "gc" and label.startswith("Concurrent Mark Cycle ") and label.endswith("ms"):
        return "cycle", None
    if collector != "zgc" and tag == "gc" and label.startswith("Pause "):
        return "pause", "top"
    if collector != "zgc" and tag == "gc,phases":
        return "subphase", None
    if collector == "zgc" and tag == "gc,phases":
        prefix, _, phase = label.partition(": ")
        if phase.startswith("Pause "):
            assert prefix in ("y", "Y", "O"), line
            return "pause", prefix
        if phase.startswith("Concurrent "):
            return "concurrent", None
    return None, None


def duration(line):
    token = line.split()[-1]
    assert token.endswith("ms"), line
    return Decimal(token[:-2])


def retained_checksums():
    total = 4096 * (128 + 256)
    longs = list(range(64, total + 1, 64))[-8192:]
    tail = [n for n in range(total - 128, total + 1) if n % 64][-64:]
    workers = []
    total_checksum = 1
    for worker_id in range(4):
        checksum = 1
        for sequence in longs + tail:
            token = (73 * 31 + worker_id * 997 + sequence * 17) % (2**16)
            checksum = (31 * checksum + token) & MASK
        workers.append(f"{checksum:016x}")
        total_checksum = (31 * total_checksum + checksum) & MASK
    return workers, f"{total_checksum:016x}"


def rank(samples, percent):
    return sorted(samples)[(len(samples) * percent + 99) // 100 - 1]


def assert_decimal(summary, key, expected):
    observed = Decimal(summary[key])
    assert abs(observed - expected) <= Decimal(5).scaleb(observed.as_tuple().exponent - 1), (
        key, expected, observed,
    )


def verify_arm(run_dir, collector, command, archived, summary, used_identities):
    assert command == [
        JDK, "-Xms512m", "-Xmx512m", "-XX:ActiveProcessorCount=4", *COLLECTOR_OPTIONS[collector],
        LOG, "-cp", ".lab-data/classes", "GcCollectorsLab", ".lab-data/seed.txt",
    ], command
    raw_path = run_dir / f"{collector}.txt"
    raw = raw_path.read_text().splitlines()
    raw_start, raw_window, raw_end = window(raw)
    arc_start, arc_window, arc_end = window(archived)
    assert (raw_start, raw_end) == (arc_start, arc_end)
    raw_selected = [line for line in raw_window if kind(line, collector)[0] in ("pause", "stall")]
    arc_selected = [line for line in arc_window if kind(line, collector)[0] in ("pause", "stall")]
    assert raw_selected == arc_selected, (raw_path, len(raw_selected), len(arc_selected))
    raw_kinds = Counter(kind(line, collector)[0] for line in raw_window)
    arc_kinds = Counter(kind(line, collector)[0] for line in arc_window)
    for line in arc_window:
        assert line in raw_window, line
    assert arc_kinds["subphase"] == 0
    pauses = [duration(line) for line in raw_selected if kind(line, collector)[0] == "pause"]
    stalls = [duration(line) for line in raw_selected if kind(line, collector)[0] == "stall"]
    prefixes = Counter(decorator for line in raw_selected
                       for event, decorator in (kind(line, collector),) if event == "pause")
    assert all(prefixes[prefix] > 0 for prefix in ("y", "Y", "O")) if collector == "zgc" else prefixes["top"] > 0
    if collector == "zgc":
        assert arc_kinds["cycle"] >= 1 and arc_kinds["concurrent"] >= 1
    if collector == "g1":
        assert raw_kinds["subphase"] >= 1 and arc_kinds["cycle"] >= 1

    jvm = fields(one(raw, "JVM "))
    identity = jvm["pid"], jvm["started_ms"]
    assert identity not in used_identities, identity
    used_identities.add(identity)
    assert jvm["runtime"] == "21.0.10+7-LTS" and jvm["vendor"] == "Eclipse_Adoptium"
    assert jvm["arch"] == "aarch64" and jvm["processors"] == "4"
    flags = fields(one(raw, "FLAGS "))
    assert flags == dict(initial_heap_bytes="536870912", max_heap_bytes="536870912", active_processors="4",
                         **{name: str(collector == name).lower() for name in COLLECTOR_OPTIONS},
                         zgenerational=str(collector == "zgc").lower())
    assert {key: int(value) for key, value in fields(one(raw, "WORKLOAD ")).items()} == WORKLOAD
    for name in ("JVM ", "FLAGS ", "WORKLOAD ", "TOTAL "):
        assert one(raw, name) == one(archived, name)
    for name in ("BATCH_NS ", "WORKER "):
        raw_rows = [line for line in raw if line.startswith(name)]
        assert len(raw_rows) == 4
        assert raw_rows == [line for line in archived if line.startswith(name)]
        assert all(raw.index(line) > raw.index(raw_end) for line in raw_rows)
    assert raw.index(one(raw, "TOTAL ")) > raw.index(raw_end)
    checksums, expected_total = retained_checksums()
    workers = [fields(line) for line in raw if line.startswith("WORKER ")]
    for worker_id, row in enumerate(workers):
        assert row == dict(id=str(worker_id), warmup_arrays="524288", measured_arrays="1048576",
                           measured_long_writes="16384", retained_arrays="8256",
                           checksum=checksums[worker_id]), row
    samples = []
    for worker_id, row in enumerate(fields(line) for line in raw if line.startswith("BATCH_NS ")):
        assert int(row["worker"]) == worker_id
        times = [int(n) for n in row["samples"].split(",")]
        assert len(times) == 256 and min(times) > 0
        samples.extend(times)
    total = fields(one(raw, "TOTAL "))
    assert (total["arrays"], total["payload_bytes"], total["batches"], total["checksum"]) == (
        "4194304", "17179869184", "1024", expected_total,
    )
    elapsed = Decimal(total["wall_ns"])
    cpu = Decimal(total["cpu_ns"])
    assert elapsed > 0 and cpu > 0
    assert int(summary["pauses"]) == len(pauses)
    assert int(summary["allocation_stalls"]) == len(stalls)
    if stalls:
        assert_decimal(summary, "allocation_stall_max_ms", max(stalls))
    else:
        assert summary["allocation_stall_max_ms"] == "NA"
    for key, expected in {
        "arrays_per_s": Decimal(4194304) * 10**9 / elapsed,
        "gib_per_s": Decimal(16) * 10**9 / elapsed,
        "cpu_ms_per_1000_arrays": cpu / 1000 / 4194304,
        "batch_p99_ms": Decimal(rank(samples, 99)) / 10**6,
        "pause_p50_ms": rank(pauses, 50),
        "pause_p99_ms": rank(pauses, 99),
        "pause_max_ms": max(pauses),
        "pause_sum_ms": sum(pauses),
    }.items():
        assert_decimal(summary, key, expected)
    print(f"PASS pid={identity[0]} started_ms={identity[1]} collector={collector} "
          f"pause={len(pauses)} stall={len(stalls)} batch={len(samples)} "
          f"pause_prefixes={dict(prefixes)} full_cycles={raw_kinds['cycle']} "
          f"archived_cycle_examples={arc_kinds['cycle']} full_subphases={raw_kinds['subphase']} "
          f"source={raw_path}")


def verify(path):
    seen = set()
    expected_orders = {"fresh.txt": ["g1,parallel,zgc", "parallel,zgc,g1"],
                       "after-reset.txt": ["zgc,g1,parallel"]}
    orders = []
    command, pending, run_dir = None, None, None
    for line in path.read_text().splitlines():
        if line.startswith("RUN order="):
            assert command is None and pending is None
            info = fields(line)
            orders.append(info["order"])
            run_dir = Path(info["raw_directory"])
            arms = []
        elif line.startswith("COMMAND "):
            assert command is None and pending is None
            command = shlex.split(line)[1:]
            archived = []
        elif line.startswith("SUMMARY "):
            assert command is not None and pending is None
            summary = fields(line)
            pending = summary["collector"]
            verify_arm(run_dir, pending, command, archived, summary, seen)
            arms.append(pending)
            command = None
        elif line.startswith("EXIT "):
            assert fields(line) == dict(collector=pending, code="0")
            pending = None
        elif line == "RUN complete":
            assert command is None and pending is None and ",".join(arms) == orders[-1]
        elif command is not None:
            archived.append(line)
    assert command is None and pending is None
    assert orders == expected_orders[path.name]
    assert len(seen) == len(orders) * 3
    print(f"PASS {path.name} orders={orders} unique_JVMs={len(seen)}")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
