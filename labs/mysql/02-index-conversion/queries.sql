SELECT VERSION() AS mysql_version, @@version_compile_machine AS architecture,
       @@server_uuid AS server_uuid, @@sql_mode AS sql_mode,
       @@character_set_connection AS connection_character_set,
       @@collation_connection AS connection_collation,
       @@optimizer_switch AS optimizer_switch\G

SHOW CREATE TABLE orders\G
SHOW INDEX FROM orders;
SELECT COUNT(*) AS total, COUNT(DISTINCT order_no) AS distinct_order_numbers,
       MIN(id) AS min_id, MAX(id) AS max_id,
       SUM(HEX(order_no) <> HEX(CAST(id AS CHAR CHARACTER SET ascii))) AS noncanonical_order_numbers,
       SUM(OCTET_LENGTH(payload)) AS payload_bytes
FROM orders;

SELECT 'string_literal' AS comparison;
EXPLAIN FORMAT=TRADITIONAL SELECT id, order_no FROM orders WHERE order_no = '4200';
SHOW WARNINGS;
EXPLAIN ANALYZE FORMAT=TREE SELECT id, order_no FROM orders WHERE order_no = '4200';
SHOW WARNINGS;
SELECT id, order_no FROM orders WHERE order_no = '4200';
SHOW WARNINGS;

SELECT 'integer_literal' AS comparison;
EXPLAIN FORMAT=TRADITIONAL SELECT id, order_no FROM orders WHERE order_no = 4200;
SHOW WARNINGS;
EXPLAIN ANALYZE FORMAT=TREE SELECT id, order_no FROM orders WHERE order_no = 4200;
SHOW WARNINGS;
SELECT id, order_no FROM orders WHERE order_no = 4200;
SHOW WARNINGS;
