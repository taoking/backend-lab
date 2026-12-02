import fcntl
import hashlib
import os
from pathlib import Path
import re
import selectors
import shlex
import shutil
import signal
import subprocess
import sys


STATE = Path(".lab-data")
CLASSES = STATE / "classes"
SEED = STATE / "seed.txt"
RECORDINGS = STATE / "recordings"
PROFILER = STATE / "org-netbeans-lib-profiler-RELEASE240.jar"
PROFILER_URL = (
    "https://repo.maven.apache.org/maven2/org/netbeans/modules/org-netbeans-lib-profiler/"
    "RELEASE240/org-netbeans-lib-profiler-RELEASE240.jar"
)
PROFILER_SHA = "109601804215ed64e8b03da96224e4bf782a2c4fb09afb5ab3249d1c6a4693ab"
JVM_FLAGS = ["-Xms64m", "-Xmx64m", "-XX:+UseG1GC", "-XX:ActiveProcessorCount=4"]
PAYLOAD = "HeapRetentionLab$Payload"


def jdk_bin():
    if "JAVA_HOME" in os.environ:
        return Path(os.environ["JAVA_HOME"]) / "bin"
    home = subprocess.check_output(
        ["/usr/libexec/java_home", "-v", "21"], timeout=10, text=True
    ).strip()
    return Path(home) / "bin"


def echo_command(args):
    print("$ " + shlex.join(map(str, args)), flush=True)


def command(*args, capture=False, timeout=45):
    echo_command(args)
    result = subprocess.run(args, timeout=timeout, text=True,
                            stdout=subprocess.PIPE if capture else None)
    if result.returncode and result.stdout:
        print(result.stdout, end="")
    result.check_returncode()
    return result.stdout


def payload_row(output):
    for line in output.splitlines():
        fields = line.split()
        if len(fields) >= 4 and fields[3] == PAYLOAD:
            print(line)
            return int(fields[1]), int(fields[2])
    print("histogram_target_row=absent")
    return 0, 0


def sample(jcmd, pid, stage, paused):
    command(jcmd, str(pid), "GC.run")
    heap = command(jcmd, str(pid), "GC.heap_info", capture=True)
    print(heap, end="")
    used = re.search(r"garbage-first heap\s+total \d+K, used (\d+)K", heap)
    if used is None:
        raise RuntimeError("GC.heap_info 缺少 G1 堆占用")
    histogram = command(jcmd, str(pid), "GC.class_histogram", capture=True)
    print("histogram_exit=0")
    count, shallow_bytes = payload_row(histogram)
    totals = histogram.splitlines()[-1]
    if not totals.startswith("Total"):
        raise RuntimeError("类直方图缺少汇总行")
    print(totals)
    print(f"SAMPLE stage={stage} inserted={paused['inserted']} cache={paused['cache']} "
          f"heap_used_kib={used[1]} payload_count={count} payload_shallow_bytes={shallow_bytes}")
    return count


def reply(worker, prefix):
    with selectors.DefaultSelector() as ready:
        ready.register(worker.stdout, selectors.EVENT_READ)
        if not ready.select(timeout=15):
            raise TimeoutError(f"JVM 握手超时，等待 {prefix}")
        line = worker.stdout.readline().decode().strip()
    if not line:
        raise RuntimeError("JVM 未返回阶段标记")
    print(line, flush=True)
    if not line.startswith(prefix):
        raise RuntimeError(f"意外阶段标记，等待 {prefix}")
    return dict(field.split("=", 1) for field in line.split()[1:])


def exchange(worker, request, prefix):
    print(f"> {request}", flush=True)
    worker.stdin.write((request + "\n").encode())
    worker.stdin.flush()
    return reply(worker, prefix)


def workload(bin_dir, capacity, gc_log):
    argv = [bin_dir / "java", *JVM_FLAGS, f"-Xlog:gc:file={gc_log}",
            "-cp", CLASSES, "HeapRetentionLab", str(capacity)]
    echo_command(argv)
    return subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)


def close_worker(worker, gc_log):
    if worker.poll() is None:
        worker.terminate()
        try:
            worker.wait(timeout=3)
        except subprocess.TimeoutExpired:
            worker.kill()
            worker.wait()
    worker.stdin.close()
    worker.stdout.close()
    if gc_log.is_file():
        print(f"GC_LOG file={gc_log}")
        print(gc_log.read_text(), end="")
    print(f"JVM_EXIT pid={worker.pid} code={worker.returncode}", flush=True)


def identify(worker):
    marker = reply(worker, "READY ")
    if marker["pid"] != str(worker.pid) or marker["cache"] != "0":
        raise RuntimeError("握手 PID 或初始缓存与本次启动不符")


def up(bin_dir):
    CLASSES.mkdir(parents=True, exist_ok=True)
    if not PROFILER.is_file():
        partial = PROFILER.with_suffix(".part")
        command("curl", "--fail", "--silent", "--show-error", "--location",
                "--max-time", "45", "-o", partial, PROFILER_URL, timeout=50)
        if hashlib.sha256(partial.read_bytes()).hexdigest() != PROFILER_SHA:
            raise RuntimeError("HPROF 读取库下载校验失败")
        partial.replace(PROFILER)
    digest = hashlib.sha256(PROFILER.read_bytes()).hexdigest()
    if digest != PROFILER_SHA:
        raise RuntimeError("HPROF 读取库 SHA-256 不符，请先执行 down")
    print(f"PROFILER sha256={digest}")
    command(bin_dir / "javac", "--release", "21", "-Xlint:all", "-Werror",
            "-cp", PROFILER, "-d", CLASSES, "HeapRetentionLab.java", "HeapDumpReader.java")
    gc_log = STATE / "probe.gc.log"
    worker = workload(bin_dir, 128, gc_log)
    try:
        identify(worker)
        exchange(worker, "stop", "STOP")
        if worker.wait(timeout=5) != 0:
            raise RuntimeError("就绪探针 JVM 非正常退出")
    finally:
        close_worker(worker, gc_log)


def run_arm(bin_dir, name, capacity, batch_size, batches):
    arm = RECORDINGS / name
    if arm.is_dir():
        shutil.rmtree(arm)
    arm.mkdir(parents=True)
    print(f"ARM name={name} capacity={capacity} batch_size={batch_size} batches={batches}")
    gc_log = arm / "workload.gc.log"
    worker = workload(bin_dir, capacity, gc_log)
    try:
        identify(worker)
        counts = []
        for stage in range(1, batches + 1):
            paused = exchange(worker, f"load {batch_size}", "PAUSED ")
            count = sample(bin_dir / "jcmd", worker.pid, stage, paused)
            counts.append(count)

        dump = arm / "heap.hprof"
        command(bin_dir / "jcmd", str(worker.pid), "GC.heap_dump", dump.resolve())
        snapshot = command(bin_dir / "java", "-Xmx128m", "-cp",
                           f"{CLASSES}{os.pathsep}{PROFILER}", "HeapDumpReader", dump, capture=True)
        print(snapshot, end="")
        hprof = re.search(r"^HPROF payload_count=(\d+) .*body_length=(\d+)$", snapshot, re.MULTILINE)

        cleared = exchange(worker, "clear", "PAUSED ")
        counts.append(sample(bin_dir / "jcmd", worker.pid, "clear", cleared))
        exchange(worker, "stop", "STOP")
        if worker.wait(timeout=5) != 0:
            raise RuntimeError("负载 JVM 非正常退出")

        expected = [min(capacity, stage * batch_size) if capacity > 0 else stage * batch_size
                    for stage in range(1, batches + 1)] + [0]
        if (counts != expected or hprof is None
                or int(hprof[1]) != expected[-2] or hprof[2] != "4096"):
            raise RuntimeError(f"类直方图或 HPROF 计数偏离预期 {expected}")
        print(f"ARM_RESULT name={name} histogram={','.join(map(str, counts))} hprof={hprof[1]}")
    finally:
        close_worker(worker, gc_log)


def dispatch(action):
    if action == "up":
        up(jdk_bin())
    elif action == "seed":
        SEED.write_text("128 512 4\n")
        print(f"SEED file={SEED} capacity=128 batch_size=512 batches=4")
    elif action == "run":
        capacity, batch_size, batches = map(int, SEED.read_text().split())
        if min(capacity, batch_size, batches) < 1:
            raise ValueError("种子参数必须为正整数")
        bin_dir = jdk_bin()
        run_arm(bin_dir, "bounded", capacity, batch_size, batches)
        run_arm(bin_dir, "unbounded", 0, batch_size, batches)
    elif action == "reset":
        if RECORDINGS.is_dir():
            shutil.rmtree(RECORDINGS)
        SEED.unlink(missing_ok=True)
        print("RESET recordings=absent seed=absent")
    elif action == "down":
        if STATE.is_dir():
            shutil.rmtree(STATE)
        print("DOWN state=.lab-data removed")


def on_terminate(signum, _frame):
    raise SystemExit(128 + signum)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in {"up", "seed", "run", "reset", "down"}:
        sys.exit("用法 ./run.sh {up|seed|run|reset|down}")
    signal.signal(signal.SIGTERM, on_terminate)
    # 目录锁涵盖整个运行入口，防止另一个命令在 JVM 取样时删除本题状态。
    directory = os.open(".", os.O_RDONLY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        dispatch(sys.argv[1])
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"实验失败 {error}")
    finally:
        os.close(directory)
