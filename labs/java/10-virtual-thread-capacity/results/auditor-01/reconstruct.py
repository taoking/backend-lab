"""Independently reconstruct the two formal waves from each arm's raw records."""
import csv
import gzip
from pathlib import Path
import re
import sys


def tsv(path):
    with gzip.open(path, "rt") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def timestamps(row, *fields):
    return [int(row[field]) for field in fields]


def peak(intervals):
    events = []
    for begin, end in intervals:
        assert 0 < begin <= end
        if begin < end:
            events.extend(((begin, 1), (end, -1)))
    current = highest = 0
    for _, movement in sorted(events):
        current += movement
        highest = max(highest, current)
    assert current == 0
    return highest


def milliseconds(ns):
    return round(ns / 1_000_000, 3)


def resources(path):
    with path.open() as stream:
        rows = list(csv.DictReader(stream))
    idle = [row for row in rows if row["phase"] == "idle"]
    assert len(idle) == 2 and idle == rows[:2]
    assert len({row["pid"] for row in idle}) == 2
    assert all(row["status"] == "ok" for row in idle)
    assert all(int(row["end_epoch_ns"]) >= int(row["begin_epoch_ns"]) for row in rows)
    assert all(a["pid"] == b["pid"] for a, b in zip(rows[:2], rows[2:4]))
    assert [row["pid"] for row in rows[2:]] == [row["pid"] for row in idle] * ((len(rows) - 2) // 2)
    assert all(int(a["end_epoch_ns"]) <= int(b["begin_epoch_ns"]) for a, b in zip(rows, rows[1:]))
    samples = []
    for baseline in idle:
        active = [row for row in rows[2:] if row["pid"] == baseline["pid"]]
        assert all(row["phase"] == "active" for row in active)
        valid = [row for row in active if row["status"] == "ok"]
        starts = [int(row["begin_epoch_ns"]) for row in active]
        thread_top = max(valid, key=lambda row: int(row["threads"]))
        stats = (
            int(baseline["threads"]), int(thread_top["threads"]),
            int(baseline["fd"]), max(int(row["fd"]) for row in valid),
        )
        print("  OS", baseline["pid"], "idle/peak threads, idle/peak FD", stats,
              "valid/total", f"{len(valid)}/{len(active)}",
              "gap ms min/max", *(milliseconds(fn(b-a for a,b in zip(starts, starts[1:])))
                                   for fn in (min, max)),
              "max call pair ms", milliseconds(max(
                  int(row["end_epoch_ns"]) - int(row["begin_epoch_ns"]) for row in [baseline, *active])),
              "idle end / peak sample start epoch ns", baseline["end_epoch_ns"],
              thread_top["begin_epoch_ns"])
        samples.append((baseline["pid"], stats))
    return samples


def audit_wave(arm, wave, count):
    client = tsv(arm / f"wave-{wave}.tsv.gz")
    service = tsv(arm / f"server-{wave}.tsv.gz")
    assert [int(row["id"]) for row in client] == list(range(1, count + 1))
    gates = {int(row["gate_ns"]) for row in client}
    assert len(gates) == 1
    gate, = gates
    previous = 0
    client_intervals = []
    successful = set()
    rejected = []
    for row in client:
        submit, started, released, connect, end = timestamps(
            row, "submit_ns", "started_ns", "released_ns", "connect_ns", "end_ns")
        assert previous <= submit <= gate
        previous = submit
        if row["status"] == "ok":
            assert submit <= started <= released and gate <= released <= connect < end
            successful.add(row["id"])
            client_intervals.append((connect, end))
        else:
            assert row["status"].startswith("start: java.lang.OutOfMemoryError: unable to create native thread")
            assert not any((started, released, connect, end))
            rejected.append((row["id"], submit))
    assert len(service) == len(successful) and {row["id"] for row in service} == successful
    service_intervals = []
    accept_lags = []
    eligible_lags = []
    write_lags = []
    for row in service:
        accept, read, due, eligible, write, close = timestamps(
            row, "accept_ns", "read_ns", "due_ns", "eligible_ns", "written_ns", "close_ns")
        assert row["status"] == "ok" and 0 < accept <= read < due <= eligible <= write <= close
        assert due - read == 2_000_000_000
        service_intervals.append((read, write))
        accept_lags.append(read - accept)
        eligible_lags.append(eligible - due)
        write_lags.append(write - due)
    inflight, pending = peak(client_intervals), peak(service_intervals)
    print(arm.parent.name, arm.name, "wave", wave, "planned", count,
          "started/connected/validated/accepted/written", len(successful),
          "client overlap / server pending", inflight, pending)
    print("  client ms from gate: first submit / first connect / last connect / first end / last end",
          *(milliseconds(value - gate) for value in (
              int(client[0]["submit_ns"]), min(a for a, _ in client_intervals),
              max(a for a, _ in client_intervals), min(b for _, b in client_intervals),
              max(b for _, b in client_intervals))))
    print("  service max ms: accept→read / due→eligible / due→write",
          *(milliseconds(max(values)) for values in (accept_lags, eligible_lags, write_lags)))
    if rejected:
        print("  native rejects", len(rejected), "first ID", rejected[0][0],
              "first rejected submission before gate ms", milliseconds(gate - rejected[0][1]))
    expected = (("jdk.SocketRead", "true", len(successful)),
                ("jdk.VirtualThreadPinned", "true", 0), ("jdk.VirtualThreadPinned", "false", 0))
    settings = (arm / f"jfr-settings-{wave}.txt").read_text()
    events = (arm / f"jfr-{wave}.txt").read_text().splitlines()
    for event, request, observed in expected:
        assert all(f"{event}#{setting}" in settings for setting in
                   ("enabled=true", "stackTrace=true", "threshold=0 ns"))
        assert f"{event} request_exchange={request} count={observed}" in events
    print("  JFR request SocketRead", len(successful), "all VirtualThreadPinned", 0)
    return len(successful), inflight, resources(arm / f"os-{wave}.csv"), len(rejected)


def main(root):
    server_pids = set()
    client_pids = set()
    for phase in ("fresh", "after-reset"):
        comparisons = {}
        for count in (128, 1000, 10000):
            for mode in ("platform", "virtual"):
                arm = root / phase / f"{count}-{mode}"
                for filename in ("warm.tsv.gz", "warm-server.tsv.gz"):
                    rows = tsv(arm / filename)
                    assert sorted(int(row["id"]) for row in rows) == list(range(1, 33))
                    assert all(row["status"] == "ok" for row in rows)
                assert all(row["id"] == "-1" and row["status"] == "ok"
                           for row in tsv(arm / "between.tsv.gz"))
                first, second = [audit_wave(arm, wave, count) for wave in (1, 2)]
                assert [pid for pid, _ in first[2]] == [pid for pid, _ in second[2]]
                client_pid, server_pid = [pid for pid, _ in first[2]]
                assert client_pid not in client_pids
                client_pids.add(client_pid)
                server_pids.add(server_pid)
                comparisons[count, mode] = (first, second)
                if count == 10000 and mode == "platform":
                    packed = arm / "jvm.txt.gz"
                    log = gzip.open(packed, "rt").read() if packed.exists() else (arm / "jvm.txt").read_text()
                    warnings = re.findall(r"^\[([0-9.]+)s\].*pthread_create failed \(EAGAIN\)", log, re.M)
                    assert len(warnings) >= first[3] + second[3]
                    print("  JVM EAGAIN", len(warnings), "first/last uptime seconds", warnings[0], warnings[-1])
        for count in (128, 1000, 10000):
            for wave, (platform, virtual) in enumerate(zip(
                    comparisons[count, "platform"], comparisons[count, "virtual"]), 1):
                comparable = all(done * 100 >= count * 99 and overlap * 10 >= count * 9
                                 for done, overlap, _, _ in (platform, virtual))
                peaks = [arm[2][0][1][:2] for arm in (platform, virtual)]
                deltas = [top - idle for idle, top in peaks]
                print("comparison", phase, count, wave, "comparable", comparable,
                      "P/V deltas", *deltas, "P/V absolute peaks", *(top for _, top in peaks))
    assert len(server_pids) == 1 and len(client_pids) == 12
    print("server PID", *server_pids, "unique client JVMs", len(client_pids))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
