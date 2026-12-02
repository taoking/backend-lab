import math
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

import fcntl

HERE = Path(__file__).resolve().parent
DATA = HERE / ".lab-data"
CLASSES = DATA / "classes"
SEED_FILE = DATA / "seed.txt"
RUNS = DATA / "runs"
JVM_VERSION = "21.0.10+7-LTS"
COMMON = ("-Xms512m", "-Xmx512m", "-XX:ActiveProcessorCount=4")
GC_LOG = "-Xlog:gc=debug,gc+init=info,gc+phases=info:stdout:uptime,level,tags"
COLLECTORS = {
    "g1": ("-XX:+UseG1GC",),
    "parallel": ("-XX:+UseParallelGC",),
    "zgc": ("-XX:+UseZGC", "-XX:+ZGenerational"),
}
ENV = os.environ.copy()
for flag in ("JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVAC_OPTIONS"):
    ENV.pop(flag, None)

LOG_LINE = re.compile(r"^\[[^\]]+\]\[[^\]]+\]\[([^\]]+)\]\s+(.+)$")
DURATION = re.compile(r"\b(\d+(?:\.\d+)?)ms$")
GC_PAUSE = re.compile(r"^GC\(\d+\) Pause ")
# Generational ZGC uses y for minor collections, Y and O for major phases.
ZGC_PAUSE = re.compile(r"^GC\(\d+\) [yYO]: Pause ")
ZGC_CYCLE = re.compile(r"^GC\(\d+\) (Minor|Major) Collection .+->")
ZGC_CONCURRENT = re.compile(r"^GC\(\d+\) ([yYO]): Concurrent (Mark|Relocate) \d")
G1_CONCURRENT = re.compile(r"^GC\(\d+\) Concurrent Mark Cycle \d")


def java_tools():
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        return Path(java_home).resolve() / "bin"
    if sys.platform == "darwin":
        java_home = subprocess.check_output(
            ("/usr/libexec/java_home", "-v", "21"), text=True, timeout=10
        ).strip()
        return Path(java_home) / "bin"
    java = shutil.which("java")
    if not java:
        raise RuntimeError("JDK not found; set JAVA_HOME to Temurin 21.0.10+7")
    return Path(java).resolve().parent


def execute(command, **options):
    return subprocess.run(
        command, cwd=HERE, env=ENV, text=True, check=True, timeout=90, **options
    )


def jvm_command(java, collector, argument):
    return [
        str(java), *COMMON, *COLLECTORS[collector], GC_LOG,
        "-cp", str(CLASSES.relative_to(HERE)), "GcCollectorsLab", argument,
    ]


def values(line):
    return dict(field.split("=", 1) for field in line.split()[1:])


def one_line(lines, prefix):
    selected = [line for line in lines if line.startswith(prefix)]
    if len(selected) != 1:
        raise RuntimeError(f"expected one {prefix.strip()} line, found {len(selected)}")
    return selected[0]


def check_jvm(lines, collector):
    identity = values(one_line(lines, "JVM "))
    flags = values(one_line(lines, "FLAGS "))
    expected_flags = {
        "g1": str(collector == "g1").lower(),
        "parallel": str(collector == "parallel").lower(),
        "zgc": str(collector == "zgc").lower(),
        "zgenerational": str(collector == "zgc").lower(),
    }
    if (
        identity["runtime"] != JVM_VERSION
        or identity["vendor"] != "Eclipse_Adoptium"
        or identity["processors"] != "4"
        or flags["initial_heap_bytes"] != "536870912"
        or flags["max_heap_bytes"] != "536870912"
        or flags["active_processors"] != "4"
        or any(flags[flag] != expected for flag, expected in expected_flags.items())
    ):
        raise RuntimeError(f"unexpected JVM configuration for {collector}: {identity} {flags}")


def up():
    tools = java_tools()
    DATA.mkdir(exist_ok=True)
    CLASSES.mkdir(exist_ok=True)
    execute((str(tools / "javac"), "-d", str(CLASSES.relative_to(HERE)), "GcCollectorsLab.java"))
    print(f"BUILD javac={tools / 'javac'} classes={CLASSES.relative_to(HERE)}")
    for collector in COLLECTORS:
        lines = execute(
            jvm_command(tools / "java", collector, "--probe"),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        ).stdout.splitlines()
        check_jvm(lines, collector)
        print(f"READY collector={collector}")
        print(one_line(lines, "JVM "))
        print(one_line(lines, "FLAGS "))


def pause_evidence(lines, collector):
    pauses = []
    stalls = []
    examples = {}
    for line in lines:
        parsed = LOG_LINE.match(line)
        if not parsed:
            continue
        tag, message = parsed.groups()
        tag = tag.strip()
        duration = DURATION.search(message)
        if duration and (
            (collector != "zgc" and tag == "gc" and GC_PAUSE.match(message))
            or (collector == "zgc" and tag == "gc,phases" and ZGC_PAUSE.match(message))
        ):
            pauses.append((line, float(duration[1])))
        if duration and tag == "gc" and message.startswith("Allocation Stall "):
            stalls.append((line, float(duration[1])))
        if tag == "gc" and (cycle := ZGC_CYCLE.match(message)):
            examples.setdefault(cycle[1], line)
        if tag == "gc,phases" and (phase := ZGC_CONCURRENT.match(message)):
            examples.setdefault(phase.groups(), line)
        if tag == "gc" and G1_CONCURRENT.match(message):
            examples.setdefault("g1-cycle", line)
    return pauses, stalls, tuple(examples.values())


def percentile(samples, percentile_rank):
    ordered = sorted(samples)
    return ordered[(len(ordered) * percentile_rank + 99) // 100 - 1]


def report(lines, collector):
    check_jvm(lines, collector)
    start = one_line(lines, "WINDOW start ")
    end = one_line(lines, "WINDOW end ")
    if lines.index(start) >= lines.index(end):
        raise RuntimeError("invalid measurement window order")
    pauses, stalls, examples = pause_evidence(lines[lines.index(start) + 1 : lines.index(end)], collector)
    if not pauses:
        raise RuntimeError("no GC pauses matched within the measurement window")

    total = values(one_line(lines, "TOTAL "))
    workload = {key: int(value) for key, value in values(one_line(lines, "WORKLOAD ")).items()}
    arrays = int(total["arrays"])
    batch_count = int(total["batches"])
    payload_bytes = int(total["payload_bytes"])
    batch_lines = [line for line in lines if line.startswith("BATCH_NS ")]
    worker_lines = [line for line in lines if line.startswith("WORKER ")]
    worker_count = workload["workers"]
    per_worker = workload["measured_batches_per_worker"]
    batch_samples = []
    sampled_workers = set()
    for line in batch_lines:
        data = values(line)
        sampled_workers.add(int(data["worker"]))
        times = [int(sample) for sample in data["samples"].split(",")]
        if len(times) != per_worker or min(times) <= 0:
            raise RuntimeError("invalid worker batch samples")
        batch_samples.extend(times)
    if (
        len(worker_lines) != worker_count
        or len(batch_lines) != worker_count
        or sampled_workers != set(range(worker_count))
        or len(batch_samples) != batch_count
        or batch_count != worker_count * per_worker
        or arrays != batch_count * workload["allocs_per_batch"]
        or payload_bytes != arrays * workload["payload_bytes"]
    ):
        raise RuntimeError("invalid workload totals")

    for line in lines:
        parsed = LOG_LINE.match(line)
        if parsed:
            tag, message = parsed.groups()
            if tag.strip() == "gc,init" or message.startswith("Using "):
                print(line)
        if line.startswith(("JVM ", "FLAGS ", "WORKLOAD ")):
            print(line)
    print(start)
    chosen_logs = {line for line, _ in pauses + stalls} | set(examples)
    for line in lines[lines.index(start) + 1 : lines.index(end)]:
        if line in chosen_logs:
            print(line)
    print(end)
    for line in [*worker_lines, one_line(lines, "TOTAL "), *batch_lines]:
        print(line)

    wall_seconds = int(total["wall_ns"]) / 1e9
    cpu_ms = int(total["cpu_ns"]) / 1e6
    pause_ms = [duration for _, duration in pauses]
    stall_max = f"{max(duration for _, duration in stalls):.3f}" if stalls else "NA"
    print(
        f"SUMMARY collector={collector} arrays_per_s={arrays / wall_seconds:.3f} "
        f"gib_per_s={payload_bytes / 2**30 / wall_seconds:.6f} "
        f"cpu_ms_per_1000_arrays={cpu_ms * 1000 / arrays:.6f} "
        f"batch_p99_ms={percentile(batch_samples, 99) / 1e6:.6f} "
        f"pauses={len(pause_ms)} pause_p50_ms={percentile(pause_ms, 50):.3f} "
        f"pause_p99_ms={percentile(pause_ms, 99):.3f} pause_max_ms={max(pause_ms):.3f} "
        f"pause_sum_ms={math.fsum(pause_ms):.3f} "
        f"allocation_stalls={len(stalls)} allocation_stall_max_ms={stall_max}"
    )
    return workload, total["checksum"]


def run(order):
    if len(order) != len(COLLECTORS) or set(order) != set(COLLECTORS):
        raise RuntimeError("run order must list g1 parallel zgc exactly once")
    if not SEED_FILE.is_file() or not (CLASSES / "GcCollectorsLab.class").is_file():
        raise RuntimeError("run requires up and seed")
    java = java_tools() / "java"
    RUNS.mkdir(exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="run-", dir=RUNS))
    print(f"RUN order={','.join(order)} raw_directory={directory.relative_to(HERE)}", flush=True)

    reference = None
    for collector in order:
        log_path = directory / f"{collector}.txt"
        command = jvm_command(java, collector, str(SEED_FILE.relative_to(HERE)))
        print(f"COMMAND {shlex.join(command)}", flush=True)
        try:
            with log_path.open("w") as log:
                execute(command, stdout=log, stderr=subprocess.STDOUT)
            result = report(log_path.read_text().splitlines(), collector)
        except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as exc:
            print(f"INVALID collector={collector} log={log_path.relative_to(HERE)}", file=sys.stderr)
            if log_path.is_file():
                print("\n".join(log_path.read_text(errors="replace").splitlines()[-35:]), file=sys.stderr)
            raise RuntimeError(f"{collector} JVM failed: {exc}") from exc
        if reference is None:
            reference = result
        elif result != reference:
            raise RuntimeError("workload and checksum differ among collectors")
        print(f"EXIT collector={collector} code=0", flush=True)
    print("RUN complete")


def reset():
    for path in (SEED_FILE, RUNS):
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)
    print("RESET input and raw logs removed; compiled classes retained")


def main(args):
    # Use the existing launcher as a local advisory lock. The lock lives for the command.
    with Path(__file__).open("rb") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("another Java 03 command is running in this directory") from None
        if DATA.is_symlink():
            raise RuntimeError("refusing a symbolic link for .lab-data")
        if args and args[0] == "run":
            run(args[1:] or list(COLLECTORS))
        elif args == ["up"]:
            up()
        elif args == ["seed"]:
            if not CLASSES.is_dir():
                raise RuntimeError("seed requires up")
            SEED_FILE.write_text("73\n")
            print(f"SEED file={SEED_FILE.relative_to(HERE)} value=73")
        elif args == ["reset"]:
            reset()
        elif args == ["down"]:
            if DATA.exists():
                shutil.rmtree(DATA)
            print("DOWN .lab-data removed")
        else:
            raise RuntimeError("usage: ./run.sh up|seed|run [g1 parallel zgc]|reset|down")


def interrupted(signum, _frame):
    raise InterruptedError(f"interrupted by signal {signum}")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    try:
        main(sys.argv[1:])
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        sys.exit(1)
