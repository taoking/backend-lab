"""用两个 mysql CLI 事务和一个只读观测会话验证范围插入阻塞。"""

import subprocess
import sys
import threading
import time
from contextlib import ExitStack
from queue import Empty, Queue


WAIT_SECONDS = 8
DONE = "__lab_mysql_06_done__"
RANGE_READ = (
    "SELECT id FROM orders FORCE INDEX (PRIMARY) "
    "WHERE id >= 100 AND id < 130 ORDER BY id FOR UPDATE"
)
INSERT_ORDER = "INSERT INTO orders (id, amount) VALUES (115, 1)"
TARGET = "SELECT id, amount FROM orders WHERE id = 115"
SEED_SHAPE = (
    "SELECT COUNT(*), MIN(id), MAX(id), SUM(MOD(id, 10) <> 0 OR amount <> 0) FROM orders"
)
LOCK_WAIT = """\
SELECT waiter.PROCESSLIST_ID AS waiter_id, blocker.PROCESSLIST_ID AS blocker_id,
       requested.OBJECT_SCHEMA, requested.OBJECT_NAME, requested.INDEX_NAME,
       requested.LOCK_TYPE, requested.LOCK_STATUS, requested.LOCK_MODE, requested.LOCK_DATA,
       held.LOCK_TYPE, held.LOCK_STATUS, held.LOCK_MODE, held.LOCK_DATA
FROM performance_schema.data_lock_waits AS waits
JOIN performance_schema.data_locks AS requested
  ON requested.ENGINE = waits.ENGINE AND requested.ENGINE_LOCK_ID = waits.REQUESTING_ENGINE_LOCK_ID
JOIN performance_schema.data_locks AS held
  ON held.ENGINE = waits.ENGINE AND held.ENGINE_LOCK_ID = waits.BLOCKING_ENGINE_LOCK_ID
JOIN performance_schema.threads AS waiter ON waiter.THREAD_ID = waits.REQUESTING_THREAD_ID
JOIN performance_schema.threads AS blocker ON blocker.THREAD_ID = waits.BLOCKING_THREAD_ID
WHERE waiter.PROCESSLIST_ID = {b} AND blocker.PROCESSLIST_ID = {a}
  AND requested.OBJECT_SCHEMA = 'lab_mysql_06' AND requested.OBJECT_NAME = 'orders'
  AND requested.INDEX_NAME = 'PRIMARY'
  AND held.OBJECT_SCHEMA = requested.OBJECT_SCHEMA AND held.OBJECT_NAME = requested.OBJECT_NAME
  AND held.INDEX_NAME = requested.INDEX_NAME"""
A_LOCKS = """\
SELECT threads.PROCESSLIST_ID, locks.OBJECT_SCHEMA, locks.OBJECT_NAME, locks.INDEX_NAME,
       locks.LOCK_TYPE, locks.LOCK_STATUS, locks.LOCK_MODE, locks.LOCK_DATA
FROM performance_schema.data_locks AS locks
JOIN performance_schema.threads AS threads ON threads.THREAD_ID = locks.THREAD_ID
WHERE threads.PROCESSLIST_ID = {a}
  AND locks.OBJECT_SCHEMA = 'lab_mysql_06' AND locks.OBJECT_NAME = 'orders'
  AND locks.INDEX_NAME = 'PRIMARY' AND locks.LOCK_TYPE = 'RECORD'
ORDER BY locks.LOCK_DATA"""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class MysqlSession:
    def __init__(self, command, name):
        self.name = name
        self.lines = []
        self.output = Queue()
        self.process = subprocess.Popen(
            [*command, "--skip-column-names", "--unbuffered", "--skip-reconnect", "lab_mysql_06"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8",
        )
        self.reader = threading.Thread(target=self.read_output, daemon=True)
        self.reader.start()

    def read_output(self):
        for line in self.process.stdout:
            self.output.put(line.rstrip())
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
        print(f"[{self.name}] > {sql};", flush=True)
        # CLI 串行执行，只有前一条 SQL 成功返回后才会输出标记。
        self.process.stdin.write(f"{sql};\nSELECT '{DONE}';\n")
        self.process.stdin.flush()

    def receive(self, timeout=WAIT_SECONDS):
        deadline = time.monotonic() + timeout
        while True:
            try:
                line = self.output.get(timeout=max(0, deadline - time.monotonic()))
            except Empty:
                return None
            require(line is not None, f"{self.name} 的 mysql CLI 在返回完成回执前退出")
            if line == DONE:
                rows, self.lines = self.lines, []
                print(f"[{self.name}] < SQL 完成（{len(rows)} 行输出）", flush=True)
                return rows
            print(f"[{self.name}] < {line}", flush=True)
            require(not line.startswith("ERROR "), f"{self.name} 的 SQL 出错")
            self.lines.append(line)

    def finish(self):
        rows = self.receive()
        require(rows is not None, f"等待 {self.name} 的 SQL 完成回执超时")
        return rows

    def query(self, sql):
        self.send(sql)
        return self.finish()


def configure(session, isolation):
    session.query(f"SET SESSION TRANSACTION ISOLATION LEVEL {isolation}")
    session.query("SET SESSION innodb_lock_wait_timeout = 30")
    settings, = session.query(
        "SELECT CONNECTION_ID(), @@transaction_isolation, @@innodb_lock_wait_timeout, @@autocommit"
    )
    connection, level, timeout, autocommit = settings.split("\t")
    require((level, timeout, autocommit) == (isolation.replace(" ", "-"), "30", "1"),
            f"{session.name} 的会话设置与设计不符")
    return int(connection)


def wait_for_insert(b, observer, wait_query):
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        if b.receive(timeout=0) is not None:
            return False
        if observer.query(wait_query):
            return True
        time.sleep(0.05)  # 限制取样频率。推进条件是回执或实际等待边。
    raise RuntimeError("等待 B 的 INSERT 完成回执或等待边超时")


def run_case(command, isolation):
    print(f"\n=== A: {isolation} / B: REPEATABLE READ ===", flush=True)
    with ExitStack() as sessions:
        a, b, observer = [
            sessions.enter_context(MysqlSession(command, name))
            for name in ("A", "B", "观测")
        ]
        observer_info, = observer.query("SELECT CONNECTION_ID(), @@server_uuid, @@performance_schema")
        observer_id, _, enabled = observer_info.split("\t")
        a_id = configure(a, isolation)
        b_id = configure(b, "REPEATABLE READ")
        require(len({a_id, b_id, int(observer_id)}) == 3 and enabled == "1",
                "需要三个独立会话及已启用的 Performance Schema")
        require(observer.query(SEED_SHAPE) == ["1000\t10\t10000\t0"], "种子形态不符")
        require(observer.query(TARGET) == [], "初始状态存在主键 115")

        plan, = a.query(f"EXPLAIN FORMAT=TRADITIONAL {RANGE_READ}")
        fields = plan.split("\t")
        require(fields[4] == "range" and fields[6] == "PRIMARY", "预期通过 PRIMARY 范围访问")
        a.query("START TRANSACTION")
        require(a.query(RANGE_READ) == ["100", "110", "120"], "A 锁定读返回的区间键不符")
        b.query("START TRANSACTION")
        b.send(INSERT_ORDER)
        wait_query = LOCK_WAIT.format(a=a_id, b=b_id)
        waited = wait_for_insert(b, observer, wait_query)

        a_locks = observer.query(A_LOCKS.format(a=a_id))
        granted = {fields[-1] for row in a_locks if (fields := row.split("\t"))[5] == "GRANTED"}
        require({"100", "110", "120"} <= granted, "未读到 A 当前持有的三条主键记录锁")
        if waited:
            print(f"观察到等待边 B({b_id}) → A({a_id})，现在提交 A", flush=True)
            a.query("COMMIT")
            b.finish()
            b.query("COMMIT")
        else:
            require(observer.query(wait_query) == [], "B 完成 INSERT 后仍报告同一等待边")
            b.query("COMMIT")
            require(observer.query(TARGET) == ["115\t1"], "B 提交后观测会话未读取到新行")
            print("A 保持事务打开时 B 已完成 INSERT 并提交，现在提交 A", flush=True)
            a.query("COMMIT")

        require(observer.query(TARGET) == ["115\t1"], "最终目标行不符")
        require(observer.query(SEED_SHAPE) == ["1001\t10\t10000\t1"], "最终数据形态不符")
        print(f"结果 {isolation}，等待边={'存在' if waited else '未观察到'}，最终新增 (115, 1)", flush=True)
        b.query("DELETE FROM orders WHERE id = 115")


if __name__ == "__main__":
    command = sys.argv[1:]
    require(command, "请从实验目录运行 make run")
    run_case(command, "REPEATABLE READ")
    run_case(command, "READ COMMITTED")
