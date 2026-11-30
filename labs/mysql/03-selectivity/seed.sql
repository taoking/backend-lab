CREATE DATABASE IF NOT EXISTS lab_mysql_03;
USE lab_mysql_03;
DROP TABLE IF EXISTS seed_ids;
CREATE TABLE seed_ids (id INT UNSIGNED NOT NULL PRIMARY KEY) ENGINE=InnoDB;

INSERT INTO seed_ids (id)
WITH digits(n) AS (
    SELECT 0 UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL
    SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL
    SELECT 8 UNION ALL SELECT 9
), numbers(n) AS (
    SELECT a.n + 10*b.n + 100*c.n + 1000*d.n + 10000*e.n
    FROM digits a CROSS JOIN digits b CROSS JOIN digits c CROSS JOIN digits d CROSS JOIN digits e
)
SELECT n + 1 FROM numbers ORDER BY n;

SELECT COUNT(*) AS seed_rows, MIN(id) AS first_id, MAX(id) AS last_id FROM seed_ids;
SELECT @@server_uuid AS server_uuid;
