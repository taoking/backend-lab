"""从原始 MXBean 和 Thread.print 栈重建监视器等待图。"""
from pathlib import Path
import re


def line_match(pattern, text):
    matches = list(re.finditer(pattern, text, re.MULTILINE))
    assert len(matches) == 1, (pattern, len(matches))
    return matches[0]


def snapshot(group, phase, expected_states, expected_held, expected_edges):
    start = line_match(rf"^MX_DETECTION phase={phase} ids=(.+) completed=(\d+)$", group)
    end = line_match(rf"^PHASE {phase}$", group)
    assert start[2] == "0"
    text = group[start.end():end.start()]
    threads = list(re.finditer(
        r"^MX_THREAD id=(\d+) name=java09-worker-([AB]) state=(\w+) waiting=(\S+) "
        r"owner_id=(-?\d+) owner=(\S+)$", text, re.MULTILINE
    ))
    states = {thread[2]: thread[3] for thread in threads}
    ids = {thread[1]: thread[2] for thread in threads}
    assert len(threads) == 2 and states == expected_states
    locks = line_match(r"^LOCKS L=(\S+) R=(\S+) worker_a=(\d+) worker_b=(\d+)$", group)
    assert ids == {locks[3]: "A", locks[4]: "B"}
    by_identity = {locks[1]: "L", locks[2]: "R"}
    held = {}
    for thread_id, identity in re.findall(r"^MX_HELD thread_id=(\d+) monitor=(\S+)", text, re.MULTILINE):
        assert identity in by_identity and identity not in held
        held[identity] = ids[thread_id]
    assert {by_identity[identity]: owner for identity, owner in held.items()} == expected_held

    edges = set()
    for thread in threads:
        _, actor, state, waiting, owner_id, owner_name = thread.groups()
        if state == "WAITING":
            assert waiting.startswith("java.util.concurrent.CountDownLatch$Sync@")
            assert owner_id == "-1" and owner_name == "null"
        else:
            assert state == "BLOCKED"
            owner = held[waiting]
            assert ids[owner_id] == owner and owner_name == f"java09-worker-{owner}"
            edges.add((actor, by_identity[waiting], owner))
            print(f"    MXBean A/B: {actor} -> {by_identity[waiting]} {waiting} -> {owner}")
    assert edges == expected_edges
    detected = (
        {ids[thread_id] for thread_id in re.findall(r"\d+", start[1])}
        if start[1] != "null" else set()
    )
    assert detected == ({"A", "B"} if len(edges) == 2 else set())
    if not edges:
        assert threads[0][4] == threads[1][4]
        print("    MXBean: A holds L; B holds R; both wait on the same release latch")
    print(f"    phase={phase} states={states} monitor_owners={expected_held} "
          f"deadlocked={start[1]} completed={start[2]}")
    return ids, states, edges, end


def dump(group, target, ids, mx_states, mx_edges):
    command = line_match(rf"^\$ \S+/jcmd {target} Thread\.print -l$", group)
    end = line_match(r"^JCMD_EXIT pid=\d+ code=0 action=reaped$", group)
    text = group[command.end():end.start()]
    assert line_match(rf"^{target}:$", text)
    # 排除转储尾部重复的死锁摘要，单独从完整工作线程栈计算边。
    stacks = text.split("Found one Java-level deadlock:", 1)[0]
    workers = re.findall(
        r'^"java09-worker-([AB])" #(\d+) .*?\bdaemon\b[^\n]*\n'
        r'\s+java.lang.Thread.State: (\w+)[^\n]*\n(.*?)(?=^"|\Z)',
        stacks, re.MULTILINE | re.DOTALL
    )
    assert len(workers) == 2
    monitors = {}
    waits = []
    for actor, thread_id, state, stack in workers:
        assert ids[thread_id] == actor and mx_states[actor] == state
        assert "LockOrderLab.lockBoth" in stack
        for action, address, monitor_type in re.findall(
            r"^\s*- (locked|waiting to lock) <(0x[\da-f]+)> \(a LockOrderLab\$(Left|Right)Monitor\)$",
            stack, re.MULTILINE
        ):
            lock = {"Left": "L", "Right": "R"}[monitor_type]
            if action == "locked":
                assert address not in monitors
                monitors[address] = (lock, actor)
            else:
                waits.append((actor, lock, address))

    edges = set()
    for actor, lock, address in waits:
        held_lock, owner = monitors[address]
        assert held_lock == lock
        edges.add((actor, lock, owner))
        print(f"    jcmd   A/B: {actor} -> {lock} {address} -> {owner}")
    assert len(waits) == len(edges) and edges == mx_edges
    if len(edges) == 2:
        assert line_match(r"^Found 1 deadlock\.$", text)
    else:
        assert "Java-level deadlock" not in text and not re.search(r"^Found \d+ deadlock", text, re.MULTILINE)
    return command, end


def reconstruct(text):
    for mode in ("opposite", "ordered"):
        group = re.split(r"^GROUP \w+$", text.split(f"GROUP {mode}\n", 1)[1], maxsplit=1,
                         flags=re.MULTILINE)[0]
        ready = line_match(r"^READY pid=(\d+) runtime=21\.0\.10\+7-LTS vendor=Eclipse Adoptium$", group)
        target = ready[1]
        jvm = line_match(
            rf"^\$ \S+/java -Xms64m -Xmx64m -XX:\+UseG1GC -cp .lab-data/classes "
            rf"LockOrderLab {mode} .lab-data/workers.txt$", group
        )
        start = line_match(r"^> START$", group)
        release = line_match(r"^> RELEASE$", group)
        print(f"  group={mode} worker_pid={target}")
        if mode == "opposite":
            *_, before = snapshot(group, "BEFORE_RELEASE", {"A": "WAITING", "B": "WAITING"},
                                  {"L": "A", "R": "B"}, set())
            ids, states, edges, sampled = snapshot(
                group, "AFTER_RELEASE", {"A": "BLOCKED", "B": "BLOCKED"},
                {"L": "A", "R": "B"}, {("A", "R", "B"), ("B", "L", "A")}
            )
            command, diag_end = dump(group, target, ids, states, edges)
            terminate = line_match(rf"^TERMINATE pid={target} reason=deadlock_scene_captured$", group)
            exit_line = line_match(rf"^JVM_EXIT pid={target} code=\d+ action=terminate$", group)
            assert jvm.start() < ready.start() < start.start() < before.start() < release.start()
            assert release.start() < sampled.start() < command.start() < diag_end.start()
            assert diag_end.start() < terminate.start() < exit_line.start() and "PHASE COMPLETE" not in group
            print("    outcome=cycle A->B->A; controlled JVM termination")
        else:
            ids, states, edges, before = snapshot(
                group, "BEFORE_RELEASE", {"A": "WAITING", "B": "BLOCKED"},
                {"L": "A"}, {("B", "L", "A")}
            )
            command, diag_end = dump(group, target, ids, states, edges)
            complete = line_match(r"^COMPLETE a=TERMINATED b=TERMINATED joined_a=true joined_b=true completed=2$", group)
            phase = line_match(r"^PHASE COMPLETE$", group)
            exit_line = line_match(rf"^JVM_EXIT pid={target} code=0 action=reaped$", group)
            assert jvm.start() < ready.start() < start.start() < before.start() < command.start()
            assert command.start() < diag_end.start() < release.start() < complete.start() < phase.start() < exit_line.start()
            print("    outcome=single edge B->A; two tasks joined after release")


def inventory(text):
    return set(re.findall(r"^(?:CONTROLLER|READY|JCMD_EXIT|JVM_EXIT) pid=(\d+)", text, re.MULTILINE))


if __name__ == "__main__":
    results = Path(__file__).resolve().parents[1]
    by_actor = {}
    for actor in ("auditor-01", "executor-01"):
        by_actor[actor] = set()
        for filename in ("fresh.txt", "after-reset.txt"):
            print(f"{actor}/{filename}")
            text = (results / actor / filename).read_text()
            reconstruct(text)
            pids = inventory(text)
            assert len(pids) == (8 if filename == "fresh.txt" else 5)
            assert not (pids & by_actor[actor])
            by_actor[actor].update(pids)
    assert not (by_actor["auditor-01"] & by_actor["executor-01"])
    print("result=pass; both independent audit runs match both executor runs; 13 distinct PIDs per actor, no overlap")
