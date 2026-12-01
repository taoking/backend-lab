"""在三个独立 mysql CLI 会话中编排两个事务并从旁取证。"""

import re
import subprocess
import sys
import threading
import time
from contextlib import ExitStack
from dataclasses import dataclass
from queue import Empty, Queue


WAIT_SECONDS = 8
END_OF_STATEMENT = "__lab_mysql_05_statement_end__"
ERROR = re.compile(r"^ERROR (\d+) \(([A-Z0-9]+)\)")
SELECT_ORDERS = "SELECT id, amount FROM orders ORDER BY id"
INITIAL_ORDERS = ["1\t0", "2\t0"]
LOCK_WAIT = """\
SELECT waiting.PROCESSLIST_ID, blocking.PROCESSLIST_ID,
       requested.OBJECT_SCHEMA, requested.OBJECT_NAME, requested.INDEX_NAME,
       requested.LOCK_DATA, requested.LOCK_MODE, held.LOCK_MODE,
       requested.LOCK_STATUS, held.LOCK_STATUS,
       requested.ENGINE_LOCK_ID, held.ENGINE_LOCK_ID
FROM performance_schema.data_lock_waits AS waits
JOIN performance_schema.data_locks AS requested
  ON requested.ENGINE = waits.ENGINE AND requested.ENGINE_LOCK_ID = waits.REQUESTING_ENGINE_LOCK_ID
JOIN performance_schema.data_locks AS held
  ON held.ENGINE = waits.ENGINE AND held.ENGINE_LOCK_ID = waits.BLOCKING_ENGINE_LOCK_ID
JOIN performance_schema.threads AS waiting ON waiting.THREAD_ID = waits.REQUESTING_THREAD_ID
JOIN performance_schema.threads AS blocking ON blocking.THREAD_ID = waits.BLOCKING_THREAD_ID
WHERE waiting.PROCESSLIST_ID = {waiter} AND blocking.PROCESSLIST_ID = {blocker}
  AND requested.OBJECT_SCHEMA = 'lab_mysql_05' AND requested.OBJECT_NAME = 'orders'
  AND requested.LOCK_TYPE = 'RECORD' AND requested.INDEX_NAME = 'PRIMARY'"""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


@dataclass
class Reply:
    label: str
    lines: list

    def errors(self):
        return [match.groups() for line in self.lines if (match := ERROR.match(line))]

    def ok(self):
        require(not self.errors(), f"{self.label} 的 SQL 出错")
        return self.lines


class MysqlSession:
    def __init__(self, command, name):
        self.name = name
        self.pending = None
        self.connection_id = None
        self.output = Queue()
        self.process = subprocess.Popen(
            [*command, "--skip-column-names", "--unbuffered", "--force", "--skip-reconnect", "lab_mysql_05"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8",
        )
        self.reader = threading.Thread(target=self.read_output, daemon=True)
        self.reader.start()

    def read_output(self):
        for line in self.process.stdout:
            self.output.put(line.rstrip(" \t\r\n"))
        self.output.put(None)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.reader.join(timeout=2)
        self.process.stdout.close()

    def send(self, sql):
        require(self.pending is None, f"{self.name} 仍有 SQL 未完成")
        print(f"[{self.name}] > {sql};", flush=True)
        self.pending = Reply(self.name, [])
        # --force 允许 SQL 报错后继续输出标记，真实错误仍会随本条语句返回。
        self.process.stdin.write(f"{sql};\nSELECT '{END_OF_STATEMENT}';\n")
        self.process.stdin.flush()

    def receive(self, timeout=WAIT_SECONDS):
        deadline = time.monotonic() + timeout
        while True:
            try:
                line = self.output.get(timeout=max(0, deadline - time.monotonic()))
            except Empty:
                return None
            require(line is not None, f"{self.name} 的 mysql CLI 提前关闭")
            if line == END_OF_STATEMENT:
                reply = self.pending
                self.pending = None
                if not reply.lines:
                    print(f"[{self.name}] < 语句完成", flush=True)
                return reply
            print(f"[{self.name}] < {line}".rstrip(), flush=True)
            self.pending.lines.append(line)

    def finish(self):
        reply = self.receive()
        require(reply is not None, f"等待 {self.name} 的 mysql CLI 输出超时")
        return reply

    def query(self, sql):
        self.send(sql)
        return self.finish().ok()


def begin(session):
    session.query("SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ")
    session.query("SET SESSION innodb_lock_wait_timeout = 30")
    settings, = session.query(
        "SELECT CONNECTION_ID(), @@transaction_isolation, @@innodb_lock_wait_timeout, @@autocommit"
    )
    connection_id, isolation, timeout, autocommit = settings.split("\t")
    require((isolation, timeout, autocommit) == ("REPEATABLE-READ", "30", "1"), "会话配置不符")
    session.connection_id = int(connection_id)
    session.query("START TRANSACTION")


def wait_for_update(worker, blocker, observer, row_id):
    """等语句返回或读取到实际等待边，轮询间隔只用于限制取样频率。"""
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        reply = worker.receive(timeout=0)
        if reply is not None:
            reply.ok()
            return False
        rows = observer.query(LOCK_WAIT.format(waiter=worker.connection_id, blocker=blocker.connection_id))
        if rows:
            require(len(rows) == 1, "预期恰好一条等待记录")
            fields = rows[0].split("\t")
            require(fields[5] == str(row_id) and fields[8:10] == ["WAITING", "GRANTED"], "记录锁不符")
            print(f"等待边 {worker.name}({worker.connection_id}) → {blocker.name}({blocker.connection_id})，主键 {row_id}", flush=True)
            return True
        time.sleep(0.05)
    raise RuntimeError(f"等待 {worker.name} 的语句完成或锁关系超时")


def update(worker, amount, row_id):
    worker.send(f"UPDATE orders SET amount = amount + {amount} WHERE id = {row_id}")


def record_deadlock(observer, a, b, victim):
    lines = observer.query("SHOW ENGINE INNODB STATUS")
    status = "\n".join(lines)
    _, header, report = status.partition("LATEST DETECTED DEADLOCK")
    report = report.partition("TRANSACTIONS\n")[0]
    rollback = re.search(r"WE ROLL BACK TRANSACTION \((\d+)\)", report)
    sections = re.split(r"\*\*\* \((\d+)\) TRANSACTION:\s*", report)
    require(header and rollback and len(sections) == 5, "缺少完整死锁诊断")
    transactions = dict(zip(sections[1::2], sections[2::2]))
    for session, sql in ((a, "UPDATE orders SET amount = amount + 1 WHERE id = 2"),
                         (b, "UPDATE orders SET amount = amount + 10 WHERE id = 1")):
        matching = [number for number, section in transactions.items()
                    if re.search(rf"\bMySQL thread id {session.connection_id},", section) and sql in section]
        require(len(matching) == 1, f"死锁诊断无法关联本组会话 {session.name}")
        require((matching[0] == rollback[1]) == (session is victim), f"死锁报告的回滚方与 {session.name} 的 CLI 回执不符")
    print(f"死锁受害者 {victim.name}({victim.connection_id})，错误 1213 (40001)", flush=True)


def run_case(command, b_order):
    print(f"\n=== A: 1 → 2；B: {b_order[0]} → {b_order[1]} ===", flush=True)
    with ExitStack() as sessions:
        a, b, observer = [sessions.enter_context(MysqlSession(command, name)) for name in ("A", "B", "观测")]
        observer.query("SELECT @@server_uuid, CONNECTION_ID()")
        a.query("UPDATE orders SET amount = 0")
        require(observer.query(SELECT_ORDERS) == INITIAL_ORDERS, "两行初始值不符")
        begin(a)
        begin(b)

        update(a, 1, 1)
        a.finish().ok()
        update(b, 10, b_order[0])
        b_waited = wait_for_update(b, a, observer, b_order[0])
        update(a, 1, 2)
        a_waited = wait_for_update(a, b, observer, 2)

        if a_waited:
            require(not b_waited, "无法推进两个尚未完成的首轮更新")
            update(b, 10, b_order[1])
            # 第二条等待边触发检测，错误和另一会话的完成回执都已可采集。
            outcomes = [(a, a.finish()), (b, b.finish())]
            victims = [session for session, reply in outcomes if reply.errors() == [("1213", "40001")]]
            require(len(victims) == 1, "预期恰好一个会话收到 1213 (40001)")
            victim = victims[0]
            record_deadlock(observer, a, b, victim)
            survivor, reply = next((session, reply) for session, reply in outcomes if session is not victim)
            reply.ok()
            survivor.query("COMMIT")
            expected_amount = 1 if survivor is a else 10
        else:
            a.query("COMMIT")
            if b_waited:
                b.finish().ok()
            update(b, 10, b_order[1])
            b.finish().ok()
            b.query("COMMIT")
            expected_amount = 11

        require(observer.query(SELECT_ORDERS) == [f"1\t{expected_amount}", f"2\t{expected_amount}"], "提交后的值不符")
        require((b_waited, a_waited) == (b_order[0] == 1, b_order[0] == 2), "等待关系与本组预期不符")
        print(f"本组通过，两行最终值均为 {expected_amount}", flush=True)


if __name__ == "__main__":
    command = sys.argv[1:]
    require(command, "请用 make run 传入 mysql CLI 命令")
    run_case(command, (1, 2))
    run_case(command, (2, 1))
