"""按 SQL 完成回执编排两个 mysql CLI 会话。"""

import subprocess
import sys
import threading
from contextlib import contextmanager
from queue import Empty, Queue
from time import monotonic


STATEMENT_DONE = "__lab_mysql_04_done__"
REPLY_TIMEOUT = 10
READ_VERSION = "SELECT version_no FROM lab_mysql_04.orders WHERE id = 1"
SESSION_INFO = (
    "SELECT CONNECTION_ID(), @@server_uuid, "
    "@@session.transaction_isolation, @@session.autocommit"
)


def expect(actual, expected, label):
    if actual != expected:
        raise RuntimeError(f"{label}预期 {expected!r}，实得 {actual!r}")


@contextmanager
def mysql_session(command, role):
    with subprocess.Popen(
        [*command, "--skip-column-names", "--unbuffered", "--skip-reconnect"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
    ) as client:
        output = Queue()

        def read_output():
            for line in client.stdout:
                output.put(line.rstrip("\r\n"))
            output.put(None)

        reader = threading.Thread(target=read_output, daemon=True)
        reader.start()

        def execute(*statements):
            for sql in statements:
                print(f"[{role}] > {sql};", flush=True)
                client.stdin.write(f"{sql};\n")
            # CLI 依序执行。读到随后 SELECT 的标记才进入下一步。
            client.stdin.write(f"SELECT '{STATEMENT_DONE}';\n")
            client.stdin.flush()

            rows = []
            deadline = monotonic() + REPLY_TIMEOUT
            while True:
                try:
                    line = output.get(timeout=max(0, deadline - monotonic()))
                except Empty as error:
                    raise RuntimeError(f"等待 {role} 的 SQL 完成回执超时") from error
                if line is None:
                    raise RuntimeError(f"{role} 的 mysql CLI 在返回完成回执前退出")
                if line == STATEMENT_DONE:
                    print(f"[{role}] < SQL 已完成", flush=True)
                    return rows
                print(f"[{role}] < {line}", flush=True)
                rows.append(line)

        try:
            yield execute
        finally:
            client.stdin.close()
            try:
                client.wait(timeout=3)
            except subprocess.TimeoutExpired:
                client.kill()
                client.wait()
            reader.join()


def compare_visibility(command, isolation, second_expected):
    print(f"\n=== A: {isolation} / B: REPEATABLE READ ===", flush=True)
    with mysql_session(command, "A") as a, mysql_session(command, "B") as b:
        b("SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        b_info, = b(SESSION_INFO)
        b_id, server_uuid, b_isolation, b_autocommit = b_info.split("\t")
        expect((b_isolation, b_autocommit), ("REPEATABLE-READ", "1"), "B 会话设置")
        b("UPDATE lab_mysql_04.orders SET version_no = 0 WHERE id = 1")
        expect(b("SELECT id, version_no FROM lab_mysql_04.orders ORDER BY id"),
               ["1\t0"], "初始表数据")

        a(f"SET SESSION TRANSACTION ISOLATION LEVEL {isolation}")
        a_info, = a(SESSION_INFO)
        a_id, a_uuid, a_isolation, a_autocommit = a_info.split("\t")
        expect((a_uuid, a_isolation, a_autocommit),
               (server_uuid, isolation.replace(" ", "-"), "1"), "A 会话设置")
        if a_id == b_id:
            raise RuntimeError("A 和 B 必须是两个连接")

        a("START TRANSACTION")
        first = a(READ_VERSION)
        expect(first, ["0"], "A 事务内第一次读取")

        b("START TRANSACTION")
        affected = b("UPDATE lab_mysql_04.orders SET version_no = 1 WHERE id = 1",
                     "SELECT ROW_COUNT()")
        expect(affected, ["1"], "B 更新的受影响行数")
        b("COMMIT")

        second = a(READ_VERSION)
        expect(a("SELECT CONNECTION_ID()"), [a_id], "A 第二次读取后的连接号")
        a("COMMIT")
        after_commit = a(READ_VERSION)
        print(f"{isolation} 的 A 读数。事务内 {first} → {second}，提交后 {after_commit}", flush=True)
        expect(second, [second_expected], "A 事务内第二次读取")
        expect(after_commit, ["1"], "A 提交后读取")


if __name__ == "__main__":
    command = sys.argv[1:]
    if not command:
        sys.exit("请从实验目录运行 make run")
    compare_visibility(command, "REPEATABLE READ", "0")
    compare_visibility(command, "READ COMMITTED", "1")
