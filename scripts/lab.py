#!/usr/bin/env python3
"""校验方向计划中的追加事件，派生当前状态和统计。支持四角色五步标准流转并兼容历史七步记录。"""
import argparse
from collections import Counter
import hashlib
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]

# 标准五步：PROPOSED -> CONFIRMED -> EXECUTED -> AUDITED -> ACCEPTED
# 同时保留 DESIGNED / IMPLEMENTED / REVIEWED / VERIFIED 与 director 以兼容历史存量记录
STAGE_SIGNERS = {
    "PROPOSED": {"owner"},
    "CONFIRMED": {"owner"},
    "DESIGNED": {"owner"},
    "IMPLEMENTED": {"executor"},
    "EXECUTED": {"executor"},
    "REVIEWED": {"reviewer"},
    "AUDITED": {"auditor"},
    "VERIFIED": {"verifier"},
    "ACCEPTED": {"coordinator", "director"},
}
NEXT_STAGES = {
    None: {"PROPOSED"},
    "PROPOSED": {"CONFIRMED", "DESIGNED"},
    "CONFIRMED": {"IMPLEMENTED", "EXECUTED"},
    "DESIGNED": {"IMPLEMENTED", "EXECUTED"},
    "IMPLEMENTED": {"EXECUTED"},
    "EXECUTED": {"AUDITED", "REVIEWED"},
    "REVIEWED": {"AUDITED", "VERIFIED"},
    "AUDITED": {"ACCEPTED"},
    "VERIFIED": {"ACCEPTED"},
    "ACCEPTED": set(),
}
ALL_ROLES = set().union(*STAGE_SIGNERS.values())
COORD_ROLES = {"coordinator", "director"}
AUDIT_ROLES = {"auditor", "reviewer", "verifier"}
EXCEPTIONS = {"BLOCKED", "FAILED"}
DISPLAY_ORDER = (
    "PROPOSED",
    "CONFIRMED",
    "DESIGNED",
    "IMPLEMENTED",
    "EXECUTED",
    "REVIEWED",
    "AUDITED",
    "VERIFIED",
    "ACCEPTED",
    "BLOCKED",
    "FAILED",
    "SUPERSEDED",
)
ACCEPTANCE = re.compile(r"acceptance(?:-[0-9]+)?\.md")
SLUG = re.compile(r"[0-9]{2}-[a-z0-9]+(?:-[a-z0-9]+)*")


def fingerprint(experiment):
    """覆盖实验、原始结果和共享环境。只排除验收书自身和 Git 忽略的临时产物。"""
    paths = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--",
         str(experiment), str(experiment.parent / "_env")], cwd=ROOT
    )
    digest = hashlib.sha256()
    for raw in sorted(set(paths.split(b"\0")) - {b""}):
        path = ROOT / raw.decode()
        if path.parent == experiment / "results" and ACCEPTANCE.fullmatch(path.name):
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"签收材料缺失或为符号链接：{path.relative_to(ROOT)}")
        mode = b"x" if path.stat().st_mode & 0o111 else b"-"
        digest.update(raw + b"\0" + mode + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def references(plan, value):
    paths = []
    for item in value.split(","):
        ref = Path(item.strip())
        path = plan.parent / ref
        if ref.is_absolute() or ".." in ref.parts or not path.resolve().is_relative_to(plan.parent.resolve()):
            raise ValueError(f"引用越界：{ref}")
        if path != path.resolve():
            raise ValueError(f"证据路径包含符号链接：{ref}")
        if subprocess.run(["git", "check-ignore", "-q", "--", str(path)], cwd=ROOT).returncode == 0:
            raise ValueError(f"引用不能归档的忽略文件：{ref}")
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"缺少证据：{ref}")
        paths.append(path)
    return paths


def read_events(plan, contents=None):
    lines = (plan.read_text() if contents is None else contents).splitlines()
    if lines.count("```lab-events") != 1:
        raise ValueError(f"{plan}: 需要唯一的 lab-events 表")
    start = lines.index("```lab-events") + 1
    try:
        end = lines.index("```", start)
    except ValueError:
        raise ValueError(f"{plan}: 未关闭事件表") from None
    for n in range(start, end):
        fields = [s.strip() for s in lines[n].split("|")]
        if len(fields) != 5 or not all(fields):
            raise ValueError(f"{plan}:{n+1}: 事件需要五个非空字段")
        yield n + 1, fields


def transition(history, stage, role):
    previous = history[-1][0] if history else None
    if role not in ALL_ROLES or previous == "SUPERSEDED":
        return False
    if stage == "SUPERSEDED":
        return previous is not None and role in COORD_ROLES
    if stage in EXCEPTIONS:
        if previous == "ACCEPTED":
            return stage == "FAILED" and role in COORD_ROLES
        return previous in STAGE_SIGNERS
    if role not in STAGE_SIGNERS.get(stage, set()):
        return False
    if previous in EXCEPTIONS:
        last_ok = next(s for s, _, _ in reversed(history) if s in STAGE_SIGNERS)
        if last_ok == "PROPOSED":
            return stage == "PROPOSED"
        return stage in {"PROPOSED", "CONFIRMED", "DESIGNED", "IMPLEMENTED", "EXECUTED"}
    return stage in NEXT_STAGES.get(previous, set())


def check_independence(slug, role, actor, history):
    """核验实施者、独立审核员与统筹验收人的身份隔离。"""
    if role in AUDIT_ROLES:
        if any(other == "owner" and person == actor for _, other, person in history):
            raise ValueError("设计者不能独立审查或验证自己的设计")
        if any((other == "executor" or other in COORD_ROLES or (other in AUDIT_ROLES and other != role))
               and person == actor for _, other, person in history):
            raise ValueError(f"{slug} 独立角色冲突：{actor}")
    elif role == "executor":
        if any((other in AUDIT_ROLES or other in COORD_ROLES) and person == actor for _, other, person in history):
            raise ValueError(f"{slug} 独立角色冲突：{actor}")
    elif role in COORD_ROLES:
        if any((other == "executor" or other in AUDIT_ROLES) and person == actor for _, other, person in history):
            raise ValueError(f"{slug} 独立角色冲突：{actor}")


def validate(plan):
    histories = {}
    signed_files = {}
    acceptances = {}
    has_entry = set()
    for n, (slug, stage, role, actor, refs) in read_events(plan):
        try:
            if not SLUG.fullmatch(slug):
                raise ValueError(f"无效题号：{slug}")
            history = histories.setdefault(slug, [])
            if not transition(history, stage, role):
                raise ValueError(f"非法流转或签署角色：{slug} → {stage} ({role})")
            check_independence(slug, role, actor, history)

            paths = references(plan, refs)
            experiment = plan.parent / slug
            results = [p for p in paths if p.is_relative_to(experiment / "results")]
            entries = {experiment / "Makefile", experiment / "run.sh"}

            if stage in STAGE_SIGNERS and stage != "PROPOSED" and not any(p.is_relative_to(experiment) for p in paths):
                raise ValueError("需要引用本题材料")
            if entries.intersection(paths):
                has_entry.add(slug)
            if stage == "IMPLEMENTED" and not entries.intersection(paths):
                raise ValueError("需要引用本实验的运行入口 Makefile 或 run.sh")
            if stage == "EXECUTED" and slug not in has_entry:
                raise ValueError("需要引用本实验的运行入口 Makefile 或 run.sh")
            if stage in {"EXECUTED", "REVIEWED", "AUDITED", "VERIFIED", "ACCEPTED"} and not results:
                raise ValueError("需要引用本题 results 下的证据")

            prior = signed_files.setdefault(slug, set())
            if stage in {"EXECUTED", "AUDITED", "VERIFIED"} and not any(
                p.suffix != ".md" and p not in prior for p in results
            ):
                raise ValueError("需要本轮独立原始输出")
            if stage in {"REVIEWED", "AUDITED", "VERIFIED"} and not any(
                p.suffix == ".md" and p not in prior and "decision PASS" in p.read_text().splitlines()
                for p in results
            ):
                raise ValueError("需要本轮独立报告及明确的通过决定")
            if stage == "ACCEPTED":
                reports = [p for p in results if p.parent == experiment / "results" and ACCEPTANCE.fullmatch(p.name)]
                if len(reports) != 1 or reports[0] in prior or "decision PASS" not in reports[0].read_text().splitlines():
                    raise ValueError("需要新的最终验收书及明确的通过决定")
                acceptances[slug] = reports[0]
            prior.update(results)
            history.append((stage, role, actor))
        except ValueError as exc:
            raise ValueError(f"{plan.relative_to(ROOT)}:{n}: {exc}") from exc

    numbers = [s.split("-", 1)[0] for s in histories]
    if len(numbers) != len(set(numbers)):
        raise ValueError(f"{plan}: 同一方向重复使用实验序号")
    for entry in plan.parent.iterdir():
        if entry.is_dir() and SLUG.fullmatch(entry.name) and entry.name not in histories:
            raise ValueError(f"{entry}: 实验未登记")
    for slug, history in histories.items():
        if history[-1][0] == "ACCEPTED":
            exp = plan.parent / slug
            report = acceptances[slug].read_text()
            if f"sha256 {fingerprint(exp)}" not in report.splitlines():
                raise ValueError(f"{slug}: 验收指纹不匹配，请核对变更并重走门禁")
    return {slug: history[-1][0] for slug, history in histories.items()}


def check_history(base):
    """与交接基线比对。旧事件和被引用的原始结果必须仍能追溯。"""
    revision = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", base + "^{commit}"], cwd=ROOT, text=True
    ).strip()
    previous = subprocess.check_output(
        ["git", "ls-tree", "-rz", "--name-only", revision, "--", "labs", "scenarios"], cwd=ROOT
    )
    for raw in previous.split(b"\0"):
        if not raw:
            continue
        rel = Path(raw.decode())
        path = ROOT / rel
        if rel.match("*/*/plan.md") and len(rel.parts) == 3:
            old = subprocess.check_output(["git", "show", f"{revision}:{rel}"], cwd=ROOT, text=True)
            if "```lab-events" not in old.splitlines():
                continue  # 治理前的计划仍保存在 Git 中
            before = [fields for _, fields in read_events(path, old)]
            after = [fields for _, fields in read_events(path)]
            if after[:len(before)] != before:
                raise ValueError(f"{rel}: 历史事件被改写")
        if len(rel.parts) >= 5 and rel.parts[3] == "results":
            changed = subprocess.run(["git", "diff", "--quiet", revision, "--", str(rel)], cwd=ROOT)
            if changed.returncode:
                raise ValueError(f"{rel}: 已提交的实验记录被修改，请保存新批次")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fingerprint", type=Path, metavar="实验目录", help="生成验收书所需内容指纹")
    parser.add_argument("--base", help="与既有提交比较，检查事件只追加、既有结果不被覆写")
    args = parser.parse_args()
    if args.base:
        check_history(args.base)
    if args.fingerprint:
        path = args.fingerprint.resolve()
        if not path.is_dir() or not SLUG.fullmatch(path.name) or not path.is_relative_to(ROOT):
            parser.error("需要仓库内的实际实验目录")
        print("sha256", fingerprint(path))
        return
    counts = Counter()
    for parent in ("labs", "scenarios"):
        for directory in sorted((ROOT / parent).glob("*/")):
            if not directory.is_dir():
                continue
            for slug, stage in validate(directory / "plan.md").items():
                print(f"{parent}/{directory.name}/{slug}\t{stage}")
                counts[stage] += 1
    print("合计", sum(counts.values()), " ".join(f"{s}={counts[s]}" for s in DISPLAY_ORDER if counts[s]))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
