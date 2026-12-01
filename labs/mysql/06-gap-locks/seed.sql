CREATE DATABASE lab_mysql_06;
USE lab_mysql_06;

CREATE TABLE orders (
  id INT NOT NULL PRIMARY KEY,
  amount INT NOT NULL
) ENGINE=InnoDB;

INSERT INTO orders (id, amount)
WITH RECURSIVE numbers AS (
  SELECT 1 AS n
  UNION ALL
  SELECT n + 1 FROM numbers WHERE n < 1000
)
SELECT n * 10, 0 FROM numbers;
