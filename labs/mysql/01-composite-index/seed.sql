CREATE DATABASE IF NOT EXISTS lab_mysql_01;
USE lab_mysql_01;
DROP TABLE IF EXISTS orders;
CREATE TABLE orders (
    id INT UNSIGNED NOT NULL PRIMARY KEY,
    tenant_id INT UNSIGNED NOT NULL,
    order_state TINYINT UNSIGNED NOT NULL,
    payload VARCHAR(100) CHARACTER SET ascii NOT NULL,
    KEY idx_tenant_state (tenant_id, order_state)
) ENGINE=InnoDB;

INSERT INTO orders (id, tenant_id, order_state, payload)
WITH digits(n) AS (
    SELECT 0 UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL
    SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL
    SELECT 8 UNION ALL SELECT 9
), numbers(n) AS (
    SELECT a.n + 10*b.n + 100*c.n + 1000*d.n
    FROM digits a CROSS JOIN digits b CROSS JOIN digits c CROSS JOIN digits d
)
SELECT n + 1, MOD(n,1000), MOD(n DIV 1000,5), RPAD(CONCAT('order-',n+1),96,'x')
FROM numbers ORDER BY n;
ANALYZE TABLE orders;
