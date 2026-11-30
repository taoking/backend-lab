#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

query_case() {
    local label=$1 projection=$2 predicate=$3
    local query="SELECT $projection FROM orders WHERE $predicate"
    printf "SELECT '%s' AS test_case;\n" "$label"
    printf 'EXPLAIN FORMAT=TRADITIONAL %s;\nEXPLAIN ANALYZE %s;\n' "$query" "$query"
    printf 'SELECT COUNT(*) AS matched, SUM(id) AS sum_id, BIT_XOR(CRC32(CONCAT_WS(CHAR(31), %s))) AS projection_crc_xor FROM (%s) AS selected_rows;\n' "$projection" "$query"
}

queries() {
    cat <<'SQL'
SELECT VERSION() AS version, @@version_compile_machine AS arch, @@server_uuid AS server_uuid, @@optimizer_switch AS optimizer_switch;
SHOW CREATE TABLE orders;
SELECT COUNT(*) AS total, COUNT(DISTINCT tenant_id) AS tenants, COUNT(DISTINCT order_state) AS states,
       COUNT(DISTINCT tenant_id,order_state) AS pairs, SUM(id) AS sum_id, SUM(LENGTH(payload)) AS payload_bytes
FROM orders;
SQL
    query_case A_prefix 'id, tenant_id, order_state' 'tenant_id=42'
    query_case B_suffix 'id, tenant_id, order_state' 'order_state=3'
    query_case C_pair_covering 'id, tenant_id, order_state' 'tenant_id=42 AND order_state=3'
    query_case D_pair_payload 'id, tenant_id, order_state, payload' 'tenant_id=42 AND order_state=3'
}

queries | docker compose -p lab-mysql -f ../_env/compose.yaml exec -T mysql \
    mysql --protocol=socket -uroot --batch --raw --verbose lab_mysql_01
