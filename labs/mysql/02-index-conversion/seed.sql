CREATE DATABASE IF NOT EXISTS lab_mysql_02;
USE lab_mysql_02;
DROP TABLE IF EXISTS orders;

CREATE TABLE orders (
    id INT UNSIGNED NOT NULL PRIMARY KEY,
    order_no VARCHAR(16) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    payload VARCHAR(100) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    KEY idx_order_no (order_no)
) ENGINE=InnoDB;

INSERT INTO orders (id, order_no, payload)
WITH digits(n) AS (
    SELECT 0 UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL
    SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL
    SELECT 8 UNION ALL SELECT 9
), ids(id) AS (
    SELECT 1 + a.n + 10 * b.n + 100 * c.n + 1000 * d.n
    FROM digits a CROSS JOIN digits b CROSS JOIN digits c CROSS JOIN digits d
)
SELECT id, CAST(id AS CHAR CHARACTER SET ascii), RPAD(CONCAT('order-', id), 96, 'x')
FROM ids ORDER BY id;

ANALYZE TABLE orders;
