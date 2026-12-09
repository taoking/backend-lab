"""Run the two preregistered comparisons in an experiment-local workspace."""
from contextlib import redirect_stdout
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

from decode import decode


DATA = Path(".lab-data").resolve()
BUILD = DATA / "build"
ROUND = DATA / "round"
JAVA = Path(os.environ["JAVA_HOME"]) / "bin/java"
MAIN = "org.openjdk.jcstress.Main"
C2 = ["-Xcomp", "-Xbatch", "-XX:-TieredCompilation", "-XX:-UseOnStackReplacement"]
LOG = ["-XX:+UnlockDiagnosticVMOptions", "-XX:+LogCompilation", "-XX:+LogVMOutput",
       "-Xlog:deoptimization=debug:file=deopt-%p.txt"]
ARMS = ("Plain", "Volatile")
SELECTOR = r"^lab\.(Plain|Volatile)Message$"


def run(command, cwd=None):
    print("$", shlex.join(map(str, command)), flush=True)
    subprocess.run(command, cwd=cwd, check=True)


def classpath():
    return f"{BUILD / 'target/classes'}:{(BUILD / 'classpath.txt').read_text().strip()}"


def up():
    version = subprocess.check_output([JAVA, "-version"], stderr=subprocess.STDOUT, text=True)
    print(version, end="")
    if os.uname().sysname != "Darwin" or os.uname().machine != "arm64":
        raise ValueError("Expected Darwin arm64")
    if "Temurin-21.0.10+7" not in version:
        raise ValueError("Expected Temurin 21.0.10+7")
    run(["xcrun", "clang", "--version"])
    run(["xcrun", "llvm-objdump", "--version"])
    BUILD.mkdir(parents=True, exist_ok=True)
    shutil.copyfile("pom.xml", BUILD / "pom.xml")
    shutil.copytree("src", BUILD / "src", dirs_exist_ok=True)
    run(["mvn", "-v"])
    with (DATA / "maven.log").open("w") as log:
        command = ["mvn", "-B", f"-Dmaven.repo.local={DATA / 'm2'}", "clean", "compile",
                   "org.apache.maven.plugins:maven-dependency-plugin:3.7.1:build-classpath",
                   "-Dmdep.outputFile=classpath.txt",
                   "org.apache.maven.plugins:maven-dependency-plugin:3.7.1:tree",
                   "-DoutputFile=dependency-tree.txt"]
        print("$", shlex.join(command), flush=True)
        subprocess.run(command, cwd=BUILD, stdout=log, stderr=subprocess.STDOUT, check=True)
    print((BUILD / "dependency-tree.txt").read_text(), end="")
    run([JAVA, "-cp", classpath(), MAIN, "-l", "-t", SELECTOR])
    instance = DATA / "instance"
    if not instance.exists():
        instance.write_text(str(uuid.uuid4()) + "\n")
    print("build_instance=" + instance.read_text().strip())


def seed():
    instance = (DATA / "instance").read_text().strip()
    ROUND.mkdir()
    print(f"build_instance={instance} empty_round=true")
    run([JAVA, "-cp", classpath(), "lab.FieldOffsets"])


def commands(methods):
    return [f"-XX:CompileCommand={option},{method}" for method in methods
            for option in ("compileonly", "dontinline", "print")]


def describe_version(xml, output, method, directory):
    compile_id, entry, assembly = decode(output, method, directory)
    xml_method = method.replace("::", " ")
    records = [line for line in xml.splitlines()
               if f"method='{xml_method} " in line and line.startswith(
                   ("<task_queued ", "<nmethod ", "<make_not_compilable "))]
    nmethods = [line for line in records if line.startswith("<nmethod ")]
    if (len(nmethods) != 1 or f"compile_id='{compile_id}'" not in nmethods[0]
            or "compiler='c2'" not in nmethods[0] or "compile_kind=" in nmethods[0]
            or int(re.search(r" entry='([^']+)'", nmethods[0])[1], 16) != entry
            or any(line.startswith("<make_not_compilable ") for line in records)):
        raise ValueError(f"Cannot match unique C2 entry for {method}: {records}")
    if not any("blocking='1'" in line and "comment='must_be_compiled'" in line
               and f"compile_id='{compile_id}'" in line for line in records):
        raise ValueError(f"Missing blocking first-entry compilation for {method}")
    changes = [line for line in xml.splitlines() if f"compile_id='{compile_id}'" in line
               and line.startswith(("<make_not_entrant", "<deoptimized", "<uncommon_trap"))]
    print("\n".join(records))
    print("runtime_version_changes:", changes)
    print(assembly)
    if changes:
        raise ValueError(f"Runtime version change for {method}")
    return compile_id, entry


def fork_results(report):
    per_fork, _ = report.split("RUN RESULTS:", 1)
    clean_exit = "(Results: 4 planned; 4 passed, 0 failed, 0 soft errs, 0 hard errs)"
    if clean_exit not in per_fork:
        raise ValueError("Expected four successful jcstress forks")
    header = re.compile(r"^\.+ \[OK\] lab\.(Plain|Volatile)Message$", re.M)
    forks = []
    parts = re.split(header, per_fork)
    print(parts[0][parts[0].index("  Test configuration:"):].strip())
    print(clean_exit)
    totals = {arm: [0, 0, 0] for arm in ARMS}
    for arm, section in zip(parts[1::2], parts[2::2]):
        config, output = section.split("  VM output stream:", 1)
        fork = re.search(r"Fork: #(\d+)", config)[1]
        print(f"lab.{arm}Message fork=#{fork}" + config.rstrip())
        rows = re.findall(r"^[ \t]+(0, -1|1, 0|1, 42)[ \t]+([0-9,]+)", config, re.M)
        counts = {outcome: int(count.replace(",", "")) for outcome, count in rows}
        expected = ("0, -1", "1, 0", "1, 42")
        if set(counts) != set(expected):
            raise ValueError("Incomplete outcome table")
        for index, outcome in enumerate(expected):
            totals[arm][index] += counts[outcome]
        forks.append((arm, fork, output))
    if sorted((arm, fork) for arm, fork, _ in forks) != [
        (arm, fork) for arm in ARMS for fork in ("1", "2")
    ]:
        raise ValueError("Incomplete per-fork results")
    for arm, (not_ready, stale, ready) in totals.items():
        total = not_ready + stale + ready
        print(f"{arm}: 0,-1={not_ready} 1,0={stale} 1,42={ready} "
              f"total={total} ready_samples={stale + ready}")
        if total < 100_000 or stale + ready == 0 or (arm == "Volatile" and stale):
            raise ValueError(f"{arm}: insufficient samples or forbidden outcome")
    return forks


def message():
    directory = ROUND / "message"
    directory.mkdir()
    methods = [f"lab.{arm}Message::{actor}" for arm in ARMS for actor in ("writer", "reader")]
    flags = C2 + LOG + ["-XX:LogFile=actor-%p.xml"] + commands(methods)
    temp = directory / "tmp"
    temp.mkdir()
    command = [JAVA, f"-Djava.io.tmpdir={temp}", "-cp", classpath(), MAIN, "-t", SELECTOR, "-af", "NONE", "-sc", "false",
               "-c", "2", "-f", "2", "-fsm", "1", "-iters", "3", "-time", "500",
               "-jvmArgs", " ".join(flags), "-vv", "-r", "report"]
    print("$", shlex.join(map(str, command)), flush=True)
    with (directory / "jcstress.txt").open("w") as log:
        result = subprocess.run(command, cwd=directory, stdout=log, stderr=subprocess.STDOUT)
    print(f"jcstress_exit={result.returncode}", flush=True)
    if result.returncode:
        raise ValueError("jcstress failed; see round/message/jcstress.txt")
    forks = fork_results((directory / "jcstress.txt").read_text())
    matched = set()
    with (directory / "actor-code.txt").open("w") as evidence:
        for path in sorted(directory.glob("actor-*.xml")):
            xml = path.read_text(errors="replace")
            arm = next((arm for arm in ARMS if f"lab.{arm}Message reader " in xml), None)
            if arm is None:
                continue  # jcstress JVM capability probe.
            if "org.openjdk.jcstress.ForkedMain" not in xml or "</hotspot_log>" not in xml:
                raise ValueError(f"Incomplete measured fork log: {path.name}")
            pid = re.search(r"<hotspot_log[^>]+process='(\d+)'", xml)[1]
            with redirect_stdout(evidence):
                print(f"\n{path.name} arm={arm}")
                for match in re.findall(r"<hotspot_log[^>]+>|<args>.*?</args>|<command>.*?</command>",
                                        xml, re.S):
                    print(match)
                relevant = [line for line in (directory / f"deopt-{pid}.txt").read_text().splitlines()
                            if f"{arm}Message" in line]
                print("target_unified_deoptimization_log:", relevant)
                if relevant:
                    raise ValueError("Actor deoptimization recorded")
                addresses = []
                for method in methods:
                    if f".{arm}Message::" in method:
                        _, entry = describe_version(xml, xml, method, directory)
                        addresses.append(f"0x{entry:016x}:")
                matches = [(name, fork) for name, fork, output in forks
                           if name == arm and all(address in output for address in addresses)]
                if len(matches) != 1 or matches[0] in matched:
                    raise ValueError(f"Cannot identify per-fork jcstress outcome table for PID {pid}")
                matched.add(matches[0])
                print(f"Matched native code ranges in jcstress per-fork VM output: {matches[0]}")
    print(f"matched_c2_forks={sorted(matched)}")
    if len(matched) != len(forks):
        raise ValueError("Actor evidence does not cover every measured fork")


def spin():
    directory = ROUND / "spin"
    directory.mkdir()
    for index, arm in enumerate(ARMS * 3, 1):
        method = f"lab.Spin${arm}::await"
        trial = directory / f"{index}-{arm.lower()}"
        trial.mkdir()
        command = [JAVA, *C2, *LOG, "-XX:LogFile=jit.xml", *commands([method]),
                   "-cp", classpath(), "lab.Spin", arm.lower()]
        print("$", shlex.join(map(str, command)), flush=True)
        with (trial / "stdout.txt").open("w") as log:
            start = time.monotonic()
            with subprocess.Popen(command, cwd=trial, stdout=log, stderr=subprocess.STDOUT) as child:
                try:
                    child.wait(timeout=max(0, start + 4 - time.monotonic()))
                    timed_out = False
                except subprocess.TimeoutExpired:
                    timed_out = True
                    child.kill()
                    child.wait()
                elapsed = time.monotonic() - start
        try:
            os.kill(child.pid, 0)
        except ProcessLookupError:
            pass
        else:
            raise ValueError(f"PID still exists: {child.pid}")
        output = (trial / "stdout.txt").read_text()
        print(f"trial={index} arm={arm} pid={child.pid} timeout={timed_out} "
              f"exit={child.returncode} elapsed={elapsed:.3f}s reaped=true")
        for line in output.splitlines():
            if line.startswith(("SPIN_START", "WRITER_DONE", "READER_DONE")):
                print(line)
        with (trial / "code.txt").open("w") as evidence, redirect_stdout(evidence):
            print(f"trial={index} arm={arm} pid={child.pid}")
            relevant = [line for line in (trial / f"deopt-{child.pid}.txt").read_text().splitlines()
                        if "lab.Spin" in line]
            print("target_unified_deoptimization_log:", relevant)
            if relevant:
                raise ValueError("Spin deoptimization recorded")
            describe_version((trial / "jit.xml").read_text(), output, method, trial)
        expected_exit = -signal.SIGKILL if timed_out else 0
        if (child.returncode != expected_exit or "WRITER_DONE " not in output
                or ("READER_DONE " in output) == timed_out):
            raise ValueError("Unexpected child lifecycle; see stdout.txt")


def measure():
    if any(ROUND.iterdir()):
        raise ValueError("Run reset and seed before another measurement")
    message()
    spin()


def reset():
    shutil.rmtree(ROUND)
    print("round_removed=true build_instance=" + (DATA / "instance").read_text().strip())


def down():
    if DATA.exists():
        shutil.rmtree(DATA)
    print(f"workspace_removed={not DATA.exists()}")


ACTIONS = {"up": up, "seed": seed, "run": measure, "reset": reset, "down": down}
if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ACTIONS:
        sys.exit("Usage: ./run.sh {up|seed|run|reset|down}")
    ACTIONS[sys.argv[1]]()
