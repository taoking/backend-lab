"""从分组原始日志复算计数和 PID，最后检查审核进程与运行目录。"""

import re
import subprocess
from pathlib import Path


RESULTS = Path(__file__).resolve().parent.parent
BATCHES = 8192
TRIALS_PER_BATCH = 128
TRIALS = BATCHES * TRIALS_PER_BATCH
JVM = re.compile(
    r"jvm pid=(\d+) vendor=Eclipse Adoptium version=21\.0\.10\+7-LTS "
    r"vm_args=\[-Xms128m, -Xmx128m, -XX:\+UseG1GC\]"
)


def require(condition, context):
    if not condition:
        raise AssertionError(context)


def verify_round(path, fresh):
    label = f"{path.parent.name}/{path.stem}"
    lines = path.read_text(encoding="utf-8").splitlines()
    records = [
        line for line in lines
        if line.startswith(("jvm ", "up probe=", "input ", "result ", "other_payload_counts "))
    ]
    require(len(records) == (10 if fresh else 8), f"{label} 结构 {records}")
    pids = []

    if fresh:
        probe, status, *records = records
        match = JVM.fullmatch(probe)
        require(match and status == "up probe=SafePublicationLab status=ready", f"{label} 探针")
        pids.append(int(match[1]))

    for index, group in enumerate(("plain", "volatile")):
        jvm, source, totals, other_values = records[index * 4:(index + 1) * 4]
        match = JVM.fullmatch(jvm)
        require(match, jvm)
        pid = int(match[1])
        pids.append(pid)
        require(
            source == f"input group={group} batches={BATCHES} trials_per_batch={TRIALS_PER_BATCH}"
            f" trials={TRIALS} platform_workers=2",
            source,
        )
        counts = re.fullmatch(
            rf"result group={group} expected=(\d+) observed=(\d+) "
            r"not_ready=(\d+) ready_42=(\d+) ready_0=(\d+) other=(\d+)",
            totals,
        )
        require(counts, totals)
        expected, observed, not_ready, ready_42, ready_0, other = map(int, counts.groups())
        require(expected == observed == not_ready + ready_42 + ready_0 + other == TRIALS, totals)
        require(ready_42 + ready_0 > 0 and other == 0, totals)
        require(group == "plain" or ready_0 == 0, totals)
        require(other_values == f"other_payload_counts group={group} values={{}}", other_values)
        print(
            f"{label} {group} pid={pid} total={observed} not_ready={not_ready} "
            f"ready_42={ready_42} ready_0={ready_0} other={other} PASS"
        )

    return pids


def main():
    batches = {}
    for name in ("executor-01", "executor-02", "auditor-01"):
        fresh = verify_round(RESULTS / name / "fresh.txt", fresh=True)
        reset = verify_round(RESULTS / name / "after-reset.txt", fresh=False)
        batches[name] = fresh + reset
    all_pids = [pid for pids in batches.values() for pid in pids]
    require(len(all_pids) == len(set(all_pids)) == 15, "三个归档批次的 JVM PID 发生重复")
    print(f"cross_batch_pids distinct={len(set(all_pids))} PASS")
    print(f"formal_observed={TRIALS * 8} historical_observed={TRIALS * 4}")

    for pid in batches["auditor-01"]:
        result = subprocess.run(["ps", "-p", str(pid), "-o", "pid="], capture_output=True, text=True)
        print(f"ps -p {pid} -o pid= -> exit={result.returncode} stdout={result.stdout.strip()!r}")
        require(result.returncode == 1 and not result.stdout.strip() and not result.stderr, str(result))
    require(not (RESULTS.parent / ".lab-data").exists(), "独立审核运行目录仍存在")
    print("audit_cleanup local_state=absent lab_pid_count=0 PASS")


if __name__ == "__main__":
    main()
