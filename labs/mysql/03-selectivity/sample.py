"""运行 MySQL 03 各档，保留计划并按主键顺序核对投影。"""

import hashlib
import re
import subprocess
import sys
import tempfile
from pathlib import Path


EXPERIMENT = Path(__file__).resolve().parent
MYSQL = [
    "docker", "compose", "-p", "lab-mysql", "-f", "../_env/compose.yaml",
    "exec", "-T", "mysql", "mysql",
    "--protocol=socket", "-uroot", "--batch", "--raw", "--skip-column-names",
    "lab_mysql_03",
]
TOTAL = 100_000
TARGETS = (100, 1000, 5000, 10000, 20000, 40000, 80000, 99900)
QUERY = "SELECT id, payload FROM lab_mysql_03.orders WHERE order_state = 1"
MARKER = b"__mysql_03_section__ "
ACTUAL = re.compile(r"\(actual [^)]*\brows=([^ ]+) loops=(\d+)\)")


def sample_statements(target):
    return {
        "settings": "SELECT VERSION(), @@version_compile_machine, @@server_uuid, "
        "@@optimizer_switch, @@eq_range_index_dive_limit, @@innodb_stats_persistent_sample_pages, "
        "@@innodb_buffer_pool_size, @@autocommit, @@transaction_isolation",
        "drop": "DROP TABLE IF EXISTS orders",
        "create": """CREATE TABLE orders (
    id INT UNSIGNED NOT NULL PRIMARY KEY,
    order_state TINYINT UNSIGNED NOT NULL,
    payload VARCHAR(256) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    KEY idx_order_state (order_state)
) ENGINE=InnoDB STATS_PERSISTENT=1 STATS_AUTO_RECALC=0""",
        "load": f"""INSERT INTO orders (id, order_state, payload)
SELECT id, MOD(7919 * (id - 1) + 17, 100000) < {target},
       RPAD(CONCAT('order-', LPAD(id, 6, '0')), 256, 'x')
FROM seed_ids ORDER BY id""",
        "analyze": "ANALYZE TABLE orders",
        "ddl": "SHOW CREATE TABLE orders",
        "indexes": "SHOW INDEX FROM orders",
        "input": """SELECT COUNT(*) AS total, SUM(order_state = 0) AS state_0,
       SUM(order_state = 1) AS state_1, MIN(OCTET_LENGTH(payload)) AS min_bytes,
       MAX(OCTET_LENGTH(payload)) AS max_bytes
FROM orders""",
        "table_stats": """SELECT last_update, n_rows, clustered_index_size, sum_of_other_index_sizes
FROM mysql.innodb_table_stats
WHERE database_name = 'lab_mysql_03' AND table_name = 'orders'""",
        "index_stats": """SELECT index_name, last_update, stat_name, stat_value, sample_size, stat_description
FROM mysql.innodb_index_stats
WHERE database_name = 'lab_mysql_03' AND table_name = 'orders'
ORDER BY index_name, stat_name""",
        "traditional": f"EXPLAIN FORMAT=TRADITIONAL {QUERY}",
        "tree": f"EXPLAIN ANALYZE FORMAT=TREE {QUERY}",
        "result": QUERY,
    }


def read_sections(output, statements):
    sections = {}
    for line in output:
        if line.startswith(MARKER):
            name = line[len(MARKER):].strip().decode("ascii")
            sections[name] = []
        else:
            sections[name].append(line)

    for name in statements:
        if name != "result" and name in sections:
            print(f"[{name}]")
            if name == "traditional":
                print("id\tselect_type\ttable\tpartitions\ttype\tpossible_keys\tkey"
                      "\tkey_len\tref\trows\tfiltered\tExtra")
            print(b"".join(sections[name]).decode("utf-8").rstrip("\n"))
    return sections


def compare_projection(rows, target):
    ordered_rows = sorted(rows, key=lambda row: int(row.split(b"\t", 1)[0]))
    actual = hashlib.sha256()
    for row in ordered_rows:
        actual.update(row)
    expected = hashlib.sha256()
    for offset in range(TOTAL):
        if (7919 * offset + 17) % TOTAL < target:
            payload = f"order-{offset + 1:06}".ljust(256, "x")
            expected.update(f"{offset + 1}\t{payload}\n".encode("ascii"))
    matches = len(rows) == target and actual.digest() == expected.digest()
    print(f"[result] actual_rows={len(rows)} expected_rows={target}")
    print(f"sha256_actual={actual.hexdigest()}")
    print(f"sha256_expected={expected.hexdigest()}")
    print(f"projection_match={'PASS' if matches else 'FAIL'}")
    return matches


def sample(target):
    statements = sample_statements(target)
    sql = "\n".join(
        f"SELECT '{MARKER.decode('ascii')}{name}';\n{statement};"
        for name, statement in statements.items()
    )
    print(f"=== K={target} ({100 * target / TOTAL:g}%) ===")
    print(f"$ {' '.join(MYSQL)} < 下列 SQL")
    print(sql, flush=True)
    with tempfile.TemporaryFile() as output:
        process = subprocess.run(MYSQL, cwd=EXPERIMENT, input=sql.encode("ascii"), stdout=output)
        output.seek(0)
        sections = read_sections(output, statements)
    print(f"mysql_exit={process.returncode}")
    if process.returncode:
        raise RuntimeError(f"K={target} MySQL 命令失败")

    checks = (
        sections["analyze"] == [b"lab_mysql_03.orders\tanalyze\tstatus\tOK\n"],
        sections["input"] == [f"{TOTAL}\t{TOTAL - target}\t{target}\t256\t256\n".encode("ascii")],
        bool(sections["table_stats"] and sections["index_stats"]),
    )
    print(f"analyze_match={checks[0]} input_match={checks[1]} stats_present={checks[2]}")
    tree = b"".join(sections["tree"]).decode("utf-8")
    root = next((line for line in tree.splitlines() if line.lstrip().startswith("->")), "")
    root_actual = ACTUAL.search(root)
    root_matches = root_actual is not None and float(root_actual[1]) == target and root_actual[2] == "1"
    print(f"root_actual_rows={root_actual[1] if root_actual else 'missing'} root_match={root_matches}")
    result_matches = compare_projection(sections["result"], target)
    if not all(checks) or not sections["traditional"] or not root_matches or not result_matches:
        raise RuntimeError(f"K={target} 输入、计划或投影核对失败")


if __name__ == "__main__":
    try:
        for k in TARGETS:
            sample(k)
    except (KeyError, OSError, RuntimeError, ValueError) as error:
        sys.exit(str(error))
