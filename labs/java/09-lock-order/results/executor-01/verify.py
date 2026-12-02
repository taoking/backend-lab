"""从两次运行的原始文本重建等待边。仅使用 Python 标准库。"""

import re
import sys
from pathlib import Path


A = "java09-worker-A"
B = "java09-worker-B"


def edges(waiting, held):
    """按同一快照里的锁标识连接等待者和持有者。"""
    return {(name, lock, held[lock]) for name, lock in waiting.items() if lock in held}


def mx_scene(group, phase):
    capture = group.split(f"MX_DETECTION phase={phase} ", 1)[1].split(f"PHASE {phase}\n", 1)[0]
    ids, completed = re.search(r"^ids=(.+) completed=(\d+)$", capture, re.M).groups()
    assert completed == "0"
    workers = re.findall(
        r"^MX_THREAD id=(\d+) name=(\S+) state=(\w+) waiting=(\S+) owner_id=(-?\d+) owner=(\S+)$",
        capture, re.M,
    )
    assert [worker[1] for worker in workers] == [A, B]
    names = {tid: name for tid, name, *_ in workers}
    held = {lock: names[tid] for tid, lock in re.findall(r"^MX_HELD thread_id=(\d+) monitor=(\S+)", capture, re.M)}
    waiting = {name: lock for _, name, state, lock, _, _ in workers if state == "BLOCKED"}
    rebuilt = edges(waiting, held)
    owners = {(name, lock, names[owner_id]) for _, name, _, lock, owner_id, owner in workers
              if owner_id != "-1" and names[owner_id] == owner}
    assert rebuilt == owners
    if phase == "AFTER_RELEASE":
        assert sorted(re.findall(r"\d+", ids)) == sorted(names)
    else:
        assert ids == "null"
    return rebuilt, held, names


def dump_scene(group, names):
    capture = re.search(
        r"(?ms)^\$ [^\n]+/jcmd \d+ Thread\.print -l\n(.*?)^JCMD_EXIT .* code=0 ", group
    ).group(1)
    assert capture.startswith(re.search(r"^READY pid=(\d+)", group, re.M).group(1) + ":\n")
    waiting = {}
    held = {}
    classes = {}
    for tid, name in names.items():
        body = re.search(rf'(?ms)^"{name}" #{tid} .*?\n(.*?)(?:\n\n|\Z)', capture).group(1)
        for action, address, kind in re.findall(
            r"- (locked|waiting to lock) <(0x[0-9a-f]+)> \(a LockOrderLab\$(Left|Right)Monitor\)", body
        ):
            assert classes.setdefault(address, kind) == kind
            if action == "locked":
                held[address] = name
            else:
                waiting[name] = address
    return edges(waiting, held), classes, capture


def verify(path):
    text = path.read_text()
    opposite, ordered = text.split("GROUP opposite\n", 1)[1].split("GROUP ordered\n", 1)
    initial_edges, initial_held, _ = mx_scene(opposite, "BEFORE_RELEASE")
    assert not initial_edges and set(initial_held.values()) == {A, B}
    for group, block, phase, expected in (
        ("opposite", opposite, "AFTER_RELEASE", {(A, "Right", B), (B, "Left", A)}),
        ("ordered", ordered, "BEFORE_RELEASE", {(B, "Left", A)}),
    ):
        mx_edges, _, names = mx_scene(block, phase)
        dump_edges, classes, capture = dump_scene(block, names)
        named_mx = {(waiter, re.search(r"\$(Left|Right)Monitor@", lock).group(1), owner)
                    for waiter, lock, owner in mx_edges}
        assert named_mx == {(waiter, classes[address], owner) for waiter, address, owner in dump_edges} == expected
        pid = re.search(r"^READY pid=(\d+)", block, re.M).group(1)
        print(f"{path.name} {group} pid={pid} phase={phase}")
        for waiter, lock, owner in sorted(mx_edges):
            print(f"  MXBean {waiter} -> {lock} -> {owner}")
        for waiter, address, owner in sorted(dump_edges):
            print(f"  jcmd   {waiter} -> {classes[address]} {address} -> {owner}")
        if group == "opposite":
            assert "Found 1 deadlock." in capture and "COMPLETE a=" not in block
            assert block.index("> RELEASE") < block.index("Thread.print -l") < block.index("TERMINATE pid=")
        else:
            assert "deadlock" not in capture.lower()
            assert block.index("Thread.print -l") < block.index("> RELEASE") < block.index("COMPLETE a=")
            assert "COMPLETE a=TERMINATED b=TERMINATED joined_a=true joined_b=true completed=2" in block
        print(f"  result={'cycle A→B→A, completed=0' if group == 'opposite' else 'one edge B→A, completed=2 after release'}")


if len(sys.argv) < 2:
    raise SystemExit("用法：python3 verify.py <运行日志> [运行日志 ...]")

for file in sys.argv[1:]:
    verify(Path(file))
