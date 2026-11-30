#!/usr/bin/env python3
"""校验方向计划中的追加事件，派生当前状态和统计。只读取工作树。"""
import argparse
from collections import Counter
import hashlib
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
STEPS = ("PROPOSED", "DESIGNED", "IMPLEMENTED", "EXECUTED", "REVIEWED", "VERIFIED", "ACCEPTED")
SIGNER = dict(zip(STEPS, ("owner", "owner", "executor", "executor", "reviewer", "verifier", "director")))
EXCEPTIONS = {"BLOCKED", "FAILED"}
INDEPENDENT = {"executor", "reviewer", "verifier", "director"}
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
        if path == experiment / "results/acceptance.md":
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"签收材料缺失或为符号链接：{path.relative_to(ROOT)}")
        digest.update(raw + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def references(plan, value):
    paths = []
    for item in value.split(","):
        ref = Path(item.strip())
        path = plan.parent / ref
        if ref.is_absolute() or ".." in ref.parts or not path.resolve().is_relative_to(plan.parent.resolve()):
            raise ValueError(f"引用越界：{ref}")
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"缺少证据：{ref}")
        paths.append(path)
    return paths


def read_events(plan):
    lines = plan.read_text().splitlines()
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
    if role not in SIGNER.values() or previous == "SUPERSEDED":
        return False
    if stage == "SUPERSEDED":
        return previous is not None and role == "director"
    if stage in EXCEPTIONS:
        if previous == "ACCEPTED":
            return stage == "FAILED" and role == "director"
        return previous in STEPS
    if role != SIGNER.get(stage):
        return False
    if previous in EXCEPTIONS:
        last_ok = next(s for s, _, _ in reversed(history) if s in STEPS)
        return stage in STEPS[:3] and STEPS.index(stage) <= STEPS.index(last_ok)
    expected = 0 if previous is None else STEPS.index(previous) + 1
    return expected < len(STEPS) and stage == STEPS[expected]


def validate(plan):
    histories = {}
    raw_by_stage = {}
    for n, (slug, stage, role, actor, refs) in read_events(plan):
        try:
            if not SLUG.fullmatch(slug):
                raise ValueError(f"无效题号：{slug}")
            history = histories.setdefault(slug, [])
            if not transition(history, stage, role):
                raise ValueError(f"非法流转或签署角色：{slug} → {stage} ({role})")
            if role in INDEPENDENT and any(
                other in INDEPENDENT and other != role and person == actor for _, other, person in history
            ):
                raise ValueError(f"{slug} 独立角色冲突：{actor}")
            paths = references(plan, refs)
            experiment = plan.parent / slug
            results = [p for p in paths if p.is_relative_to(experiment / "results")]
            if stage in STEPS[1:] and not any(p.is_relative_to(experiment) for p in paths):
                raise ValueError("需要引用本题材料")
            if stage in STEPS[3:] and not results:
                raise ValueError("需要引用本题 results 下的证据")
            if stage in ("EXECUTED", "VERIFIED") and not any(p.suffix != ".md" for p in results):
                raise ValueError("需要引用原始输出")
            if stage == "VERIFIED":
                prior = set().union(*(set(ps) for ps in raw_by_stage.get(slug, [])))
                if not any(p.suffix != ".md" and p not in prior for p in results):
                    raise ValueError("需要独立复跑输出")
            if stage == "EXECUTED":
                raw_by_stage.setdefault(slug, []).append(results)
            if stage in ("REVIEWED", "VERIFIED") and not any(p.suffix == ".md" for p in results):
                raise ValueError("需要独立报告")
            if stage == "ACCEPTED" and experiment / "results/acceptance.md" not in paths:
                raise ValueError("需要最终验收书")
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
            report = (exp / "results/acceptance.md").read_text()
            if f"sha256 {fingerprint(exp)}" not in report.splitlines():
                raise ValueError(f"{slug}: 验收指纹不匹配，请核对变更并重走门禁")
    return {slug: history[-1][0] for slug, history in histories.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fingerprint", type=Path, metavar="实验目录", help="生成验收书所需内容指纹")
    args = parser.parse_args()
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
    print("合计", sum(counts.values()), " ".join(f"{s}={counts[s]}" for s in (*STEPS, "BLOCKED", "FAILED", "SUPERSEDED") if counts[s]))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
