import csv
import ctypes
import datetime
import gzip
import os
from pathlib import Path
import platform
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time

DATA = Path(".lab-data").absolute()
TRACE = DATA / "server.tsv"
FLAGS = ["-XX:+UseG1GC", "-Xms128m", "-Xmx512m", "-XX:ActiveProcessorCount=4",
         "-Xss512k", "-XX:FlightRecorderOptions=stackdepth=64"]
HEADER = "begin_epoch_ns,end_epoch_ns,pid,threads,fd,status"
# Darwin sys/proc_info.h: PROC_PIDLISTFDS=1 and PROC_PIDLISTTHREADS=6.
# A proc_fdinfo entry and a thread ID each occupy 8 bytes.
PROC = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
PROC.proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64,
                             ctypes.c_void_p, ctypes.c_int]
BUFFER = ctypes.create_string_buffer(65536 * 8)


def command(args, **kwargs):
    return subprocess.run(args, check=True, timeout=12, **kwargs)


def jdk():
    return Path(os.environ.get("JAVA_HOME") or command(
        ["/usr/libexec/java_home", "-v", "21"], capture_output=True, text=True
    ).stdout.strip()) / "bin"


def java(*args):
    return [str(jdk() / "java"), *FLAGS, "-cp", str(DATA), "Capacity", *map(str, args)]


def fd_limit():
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    try:
        resource.setrlimit(resource.RLIMIT_NOFILE, (16384, hard))
    except (ValueError, OSError) as error:
        print("FD limit change failed:", error)
    print("FD soft/hard before", (soft, hard), "effective", resource.getrlimit(resource.RLIMIT_NOFILE))


def background():
    print("background", datetime.datetime.now(datetime.timezone.utc).isoformat(),
          "loadavg", os.getloadavg())
    rows = command(["ps", "-axo", "pid=,ppid=,pcpu=,comm="],
                   capture_output=True, text=True).stdout.splitlines()
    parsed = [row.split(maxsplit=3) for row in rows if row.strip()]
    top = sorted(parsed, key=lambda row: float(row[2]), reverse=True)[:8]
    for pid, parent, cpu, name in top:
        print("top", pid, parent, cpu, Path(name).name)
    for pid, parent, cpu, name in parsed:
        if Path(name).name in {"java", "javac", "redis-server", "beam.smp", "mysqld", "postgres",
                               "sysbench", "pgbench", "memtier_benchmark"}:
            print("workload_candidate", pid, parent, cpu, Path(name).name)


def server_pid():
    pid = int((DATA / "pid").read_text())
    result = subprocess.run(["ps", "-ww", "-p", str(pid), "-o", "command="],
                            capture_output=True, text=True, timeout=5)
    if str(TRACE) not in result.stdout or "Capacity server " not in result.stdout:
        raise RuntimeError(f"no matching server for PID {pid}")
    return pid


def probe():
    command(java("probe"), stdout=subprocess.DEVNULL)


def sample(pid):
    begin = time.time_ns()
    thread_bytes = PROC.proc_pidinfo(pid, 6, 0, BUFFER, len(BUFFER))
    fd_bytes = PROC.proc_pidinfo(pid, 1, 0, BUFFER, len(BUFFER))
    end = time.time_ns()
    valid = all(0 < size < len(BUFFER) and size % 8 == 0 for size in (thread_bytes, fd_bytes))
    status = "ok" if valid else f"error_{thread_bytes}_{fd_bytes}_{ctypes.get_errno()}"
    return begin, end, pid, thread_bytes // 8, fd_bytes // 8, status


def peak(intervals):
    events = [(time_ns, delta) for start, end in intervals if end > start > 0
              for time_ns, delta in ((start, 1), (end, -1))]
    current = highest = 0
    for _, delta in sorted(events):
        current += delta
        highest = max(current, highest)
    return highest


def rows(path):
    with path.open() as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def summarize(client, server, samples):
    from collections import Counter
    requests, service = rows(client), rows(server)
    count = lambda data, key: sum(int(row[key]) != 0 for row in data)
    errors = Counter(row["status"] for row in requests if row["status"] != "ok")
    service_status = Counter(row["status"] for row in service)
    lag = lambda start, end: max(
        (int(row[end]) - int(row[start]) for row in service if int(row[end]) and int(row[start])),
        default=0) / 1e6
    print("client", f"planned={len(requests)} started={count(requests, 'started_ns')}",
          f"connected={count(requests, 'connect_ns')} ok={len(requests)-sum(errors.values())}",
          f"inflight={peak((int(r['connect_ns']), int(r['end_ns'])) for r in requests)}",
          f"submit_ms={(int(requests[0]['gate_ns'])-int(requests[0]['submit_ns']))/1e6:.3f}",
          f"errors={dict(errors)}")
    print("server", f"accepted={len(service)} read={count(service, 'read_ns')}",
          f"eligible={count(service, 'eligible_ns')} written={count(service, 'written_ns')}",
          f"pending={peak((int(r['read_ns']), int(r['written_ns']) or int(r['close_ns'])) for r in service)}",
          f"max_accept_to_read_ms={lag('accept_ns','read_ns'):.3f}",
          f"max_due_to_eligible_ms={lag('due_ns','eligible_ns'):.3f}",
          f"max_due_to_write_ms={lag('due_ns','written_ns'):.3f} status={dict(service_status)}")
    for idle, *active in samples:
        valid = [row for row in active if row[5] == "ok"]
        if idle[5] != "ok" or not valid:
            raise RuntimeError(f"no valid idle or active OS sample for PID {idle[2]}")
        max_threads = max(r[3] for r in valid)
        print("os", f"pid={idle[2]} idle_threads={idle[3]} peak_threads={max_threads}",
              f"thread_delta={max_threads-idle[3]} idle_fd={idle[4]}",
              f"peak_fd={max(r[4] for r in valid)} samples={len(active)} valid_os={len(valid)}",
              f"max_sample_ms={max((r[1]-r[0])/1e6 for r in [idle, *active]):.3f}",
              f"max_start_gap_ms={max(((b[0]-a[0])/1e6 for a,b in zip(active, active[1:])), default=0):.3f}")


def await_marker(path, process, deadline, collect=None):
    while not path.exists():
        if process.poll() is not None:
            raise RuntimeError(f"client exited {process.returncode} before {path.name}")
        if time.monotonic() >= deadline:
            raise TimeoutError(path.name)
        if collect:
            collect()
        time.sleep(0.075 if collect else 0.03)


def wave_trace(offset, target, omit_probe=False):
    with TRACE.open("rb") as trace, target.open("wb") as output:
        output.write(trace.readline())
        trace.seek(offset)
        payload = trace.read()
        if omit_probe:
            body, _, probe_row = payload.rstrip(b"\n").rpartition(b"\n")
            if not probe_row.startswith(b"-1\t"):
                raise RuntimeError("missing server fence row")
            payload = body + b"\n" if body else b""
        output.write(payload)


def send(process):
    process.stdin.write(b"\n")
    process.stdin.flush()


def stop_client(process):
    if process.poll() is None:
        process.kill()
    process.wait(timeout=5)


def arm(batch, count, mode, pid):
    background()
    arm_dir = batch / f"{count}-{mode}"
    arm_dir.mkdir()
    probe()
    offset = TRACE.stat().st_size
    with (arm_dir / "jvm.txt").open("wb") as log:
        process = subprocess.Popen(java("client", mode, count, DATA / "ids.txt", arm_dir),
                                   stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT)
        print("arm", count, mode, "client_pid", process.pid, "server_pid", pid)
        try:
            for wave in (1, 2):
                ready = arm_dir / f"ready-{wave}"
                await_marker(ready, process, time.monotonic() + 30)
                wave_trace(offset, arm_dir / "warm-server.tsv" if wave == 1 else arm_dir / "between.tsv")
                # Probe also verifies that the selector has no live request connections.
                probe()
                offset = TRACE.stat().st_size
                print("wave", wave, "start", datetime.datetime.now(datetime.timezone.utc).isoformat())
                groups = [[sample(process.pid)], [sample(pid)]]
                with (arm_dir / f"os-{wave}.csv").open("w", newline="") as raw:
                    writer = csv.writer(raw, lineterminator="\n")
                    writer.writerow(["phase", *HEADER.split(",")])
                    for group in groups:
                        writer.writerow(["idle", *group[0]])

                    def collect():
                        for group in groups:
                            row = sample(group[0][2])
                            group.append(row)
                            writer.writerow(["active", *row])
                        raw.flush()

                    deadline = time.monotonic() + 88
                    send(process)
                    await_marker(arm_dir / f"done-{wave}", process, deadline, collect)
                print("wave", wave, "end", datetime.datetime.now(datetime.timezone.utc).isoformat())
                server_log = arm_dir / f"server-{wave}.tsv"
                # Client completion implies successful replies have been written. The
                # probe additionally fences any failed connections before the next wave.
                probe()
                wave_trace(offset, server_log, omit_probe=True)
                offset = TRACE.stat().st_size
                summarize(arm_dir / f"wave-{wave}.tsv", server_log, groups)
                recording = arm_dir / f"wave-{wave}.jfr"
                with (arm_dir / f"jfr-{wave}.txt").open("w") as output:
                    command(java("inspect", recording), stdout=output)
                recording.unlink()
                send(process)
            process.wait(timeout=10)
            if process.returncode:
                raise RuntimeError(f"client exited {process.returncode}")
        finally:
            stop_client(process)
    for path in arm_dir.glob("*.tsv"):
        with path.open("rb") as source, path.with_suffix(".tsv.gz").open("wb") as target:
            with gzip.GzipFile(filename="", mode="wb", fileobj=target, mtime=0) as packed:
                shutil.copyfileobj(source, packed)
        path.unlink()
    for pattern in ("ready-*", "done-*"):
        for marker in arm_dir.glob(pattern):
            marker.unlink()


def main(action, destination=None):
    fd_limit()
    if action == "up":
        if platform.system() != "Darwin" or platform.machine() != "arm64":
            raise RuntimeError("expected Darwin arm64")
        DATA.mkdir()
        command([str(jdk() / "javac"), "-d", str(DATA), "Capacity.java"])
        with (DATA / "server.log").open("wb") as log:
            server = subprocess.Popen(java("server", TRACE), start_new_session=True,
                                      stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        (DATA / "pid").write_text(str(server.pid))
        try:
            for _ in range(30):
                if server.poll() is not None:
                    raise RuntimeError((DATA / "server.log").read_text())
                try:
                    probe()
                    break
                except subprocess.CalledProcessError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("TCP protocol readiness failed")
        except BaseException:
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=5)
            raise
        print("ready", server.pid, "127.0.0.1:13520", "backlog=128 connect_ms=5000 read_ms=10000", FLAGS)
    elif action == "seed":
        pid = server_pid()
        probe()
        with (DATA / "ids.txt").open("x") as output:
            output.writelines(f"{index}\n" for index in range(1, 10001))
        print("seed", pid, "IDs 1..10000")
    elif action == "run":
        pid = server_pid()
        (DATA / "ids.txt").stat()
        reverse = (DATA / "reset").exists()
        with (DATA / "run-started").open("x") as marker:
            if destination:
                batch = Path(destination).absolute()
                batch.mkdir(exist_ok=False)
            else:
                batch = Path(tempfile.mkdtemp(prefix="evidence-", dir=DATA))
            marker.write(batch.name)
        print("evidence", batch.name)
        for index, count in enumerate((128, 1000, 10000)):
            modes = ("platform", "virtual")
            if (index % 2 == 1) ^ reverse:
                modes = modes[::-1]
            for mode in modes:
                arm(batch, count, mode, pid)
        background()
        shutil.copyfile(DATA / "server.log", batch / "server-jvm.txt")
    elif action == "reset":
        pid = server_pid()
        probe()
        for name in ("ids.txt", "run-started"):
            (DATA / name).unlink(missing_ok=True)
        (DATA / "reset").touch()
        print("reset", pid, "selector drained; input removed; order reversed")
    elif action == "down":
        if (DATA / "pid").exists():
            pid = server_pid()
            os.kill(pid, signal.SIGTERM)
            for _ in range(50):
                result = subprocess.run(["ps", "-p", str(pid), "-o", "stat="],
                                        capture_output=True, text=True, timeout=3)
                if not result.stdout.strip() or result.stdout.strip().startswith("Z"):
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError(f"server {pid} still present")
        if DATA.exists():
            shutil.rmtree(DATA)
        print("down", "runtime directory removed")
    else:
        raise SystemExit("usage: ./run.sh {up|seed|run [evidence-directory]|reset|down}")


if __name__ == "__main__":
    main(*sys.argv[1:])
