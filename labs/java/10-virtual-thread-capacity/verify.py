"""Recompute treatment comparisons from archived request, server and OS rows."""
import csv
from collections import Counter
import gzip
from pathlib import Path
import sys


def read(path):
    with gzip.open(path, "rt") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def overlap(rows, start, end):
    timeline = Counter()
    for row in rows:
        begin, finish = int(row[start]), int(row[end])
        if begin:
            assert finish >= begin
            timeline[begin] += 1
            timeline[finish] -= 1
    current = maximum = 0
    for instant in sorted(timeline):
        current += timeline[instant]
        maximum = max(maximum, current)
    assert current == 0
    return maximum


def report(arm, count, wave):
    warm = read(arm / "warm.tsv.gz")
    warm_server = read(arm / "warm-server.tsv.gz")
    assert [int(row["id"]) for row in warm] == list(range(1, 33))
    assert all(row["status"] == "ok" for row in warm)
    assert sorted(int(row["id"]) for row in warm_server) == list(range(1, 33))

    client = read(arm / f"wave-{wave}.tsv.gz")
    server = read(arm / f"server-{wave}.tsv.gz")
    assert [int(row["id"]) for row in client] == list(range(1, count + 1))
    assert len({row["gate_ns"] for row in client}) == 1
    gate = int(client[0]["gate_ns"])
    submit = [int(row["submit_ns"]) for row in client]
    assert submit == sorted(submit) and submit[-1] <= gate
    successes = {row["id"] for row in client if row["status"] == "ok"}
    writes = {row["id"] for row in server if row["status"] == "ok"}
    assert len(writes) == sum(row["status"] == "ok" for row in server)
    assert successes <= writes
    for row in server:
        if row["status"] == "ok":
            accept, received, due, eligible, written, close = [
                int(row[name]) for name in ("accept_ns", "read_ns", "due_ns", "eligible_ns", "written_ns", "close_ns")]
            assert 0 < accept <= received < due <= eligible <= written <= close
            assert due - received == 2_000_000_000
        row["pending_end"] = row["written_ns"] if int(row["written_ns"]) else row["close_ns"]
    inflight = overlap(client, "connect_ns", "end_ns")
    pending = overlap(server, "read_ns", "pending_end")
    started = sum(bool(int(row["started_ns"])) for row in client)
    connected = sum(bool(int(row["connect_ns"])) for row in client)
    for row in client:
        release, connect, end = (int(row[key]) for key in ("released_ns", "connect_ns", "end_ns"))
        if connect:
            assert gate <= release <= connect <= end

    with (arm / f"os-{wave}.csv").open() as stream:
        samples = list(csv.DictReader(stream))
    idle = [r for r in samples if r["phase"] == "idle"]
    assert len(idle) == 2 and len({r["pid"] for r in idle}) == 2
    all_stats = []
    for baseline in idle:
        assert baseline["status"] == "ok"
        active = [r for r in samples if r["phase"] == "active" and r["pid"] == baseline["pid"]
                  and r["status"] == "ok"]
        threads = max(int(r["threads"]) for r in active)
        fds = max(int(r["fd"]) for r in active)
        all_stats.append((int(baseline["threads"]), threads, int(baseline["fd"]), fds))
    client_stats, server_stats = all_stats
    recording = (arm / f"jfr-{wave}.txt").read_text()
    settings = (arm / f"jfr-settings-{wave}.txt").read_text()
    jfr = {}
    for event in ("jdk.SocketRead", "jdk.VirtualThreadPinned"):
        for setting in ("enabled=true", "stackTrace=true", "threshold=0 ns"):
            assert f"{event}#{setting}" in settings
        prefix = f"{event} request_exchange=true count="
        jfr[event] = int(next(line.removeprefix(prefix) for line in recording.splitlines()
                             if line.startswith(prefix)))
    errors = Counter(r["status"] for r in client if r["status"] != "ok")
    print(arm.parent.name, arm.name, wave, f"planned={count} started={started} connected={connected} "
          f"validated={len(successes)} inflight={inflight} server_pending={pending} "
          f"client_OS={client_stats} server_OS={server_stats} jfr={jfr} errors={dict(errors)}")
    return connected, inflight, len(successes), client_stats[1] - client_stats[0]


def main(base):
    for phase in ("fresh", "after-reset"):
        for count in (128, 1000, 10000):
            for wave in (1, 2):
                platform, virtual = [
                    report(base / phase / f"{count}-{mode}", count, wave)
                    for mode in ("platform", "virtual")]
                comparable = all(connected * 10 >= count * 9 and inflight * 10 >= count * 9
                                 and valid * 100 >= count * 99 for connected, inflight, valid, _ in
                                 (platform, virtual))
                verdict = "capacity_gate_not_met"
                if comparable:
                    verdict = "supports" if virtual[3] < platform[3] else "does_not_support"
                print("comparison", phase, count, wave, verdict,
                      f"thread_delta_platform={platform[3]} thread_delta_virtual={virtual[3]}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
