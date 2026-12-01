CREATE DATABASE IF NOT EXISTS lab_mysql_04;
CREATE TABLE IF NOT EXISTS lab_mysql_04.orders (
    id INT NOT NULL PRIMARY KEY,
    version_no INT NOT NULL
) ENGINE=InnoDB;

INSERT INTO lab_mysql_04.orders (id, version_no) VALUES (1, 0)
ON DUPLICATE KEY UPDATE version_no = 0;

SHOW CREATE TABLE lab_mysql_04.orders;
SELECT id, version_no FROM lab_mysql_04.orders ORDER BY id;
