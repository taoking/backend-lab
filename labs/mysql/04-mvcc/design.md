# MySQL 04 · MVCC 与事务可见性 · 运行前设计

同一事务内两次读取同一笔订单，期间另一事务更新并提交，第二次会读到哪一版？用户确认用 Python 标准库编排 `mysql` CLI，在相同读写和提交顺序下，对照 `REPEATABLE READ` 与 `READ COMMITTED` 的普通 `SELECT`。

## 固定环境和输入

- 使用[共享编排](../_env/compose.yaml)的 MySQL 8.4.13 固定摘要镜像。项目为 `lab-mysql`，绑定 `127.0.0.1:13306`，沿用 1 CPU、1280 MiB 容器内存、640 MiB 数据目录 tmpfs 和 64 MiB InnoDB 缓冲池。客户端通过容器内 Unix socket 执行。
- 使用 `lab_mysql_04.orders`，InnoDB，`id INT NOT NULL PRIMARY KEY`、`version_no INT NOT NULL`，无其他索引。每组开始前恢复并核对唯一一行 `(1, 0)`。两个会话连接同一实例，使用新连接和显式事务。A 只读，B 的隔离级别固定为 `REPEATABLE READ`，组间唯一变化是 A 的隔离级别。
- 读取 SQL 固定为 `SELECT version_no FROM lab_mysql_04.orders WHERE id = 1`。A 使用普通 `START TRANSACTION`，第一次读完后保持同一连接和事务，第二次读完才提交。B 使用 `UPDATE lab_mysql_04.orders SET version_no = 1 WHERE id = 1`。

## 执行顺序与预期

1. A 设置并回读本组隔离级别，记录连接号与实例 UUID，开启事务并读取，期望得到 `0`。
2. A 首次读取回执到达后，B 在另一连接开启事务，更新同一行，核对受影响行数为 `1` 并提交。记录 B 的连接号、隔离级别与提交成功回执。
3. B 提交回执到达后，A 在原连接和事务中再次执行同一查询。随后 A 提交，发出同一查询核对事务结束后可读到 `1`。使用客户端完成回执推进，避免用固定延时猜测提交顺序。

| 组别 | A 的隔离级别 | A 事务内两次读取 | A 提交后再读 |
| --- | --- | --- | --- |
| 基线 | `REPEATABLE READ` | `0 → 0` | `1` |
| 对照 | `READ COMMITTED` | `0 → 1` | `1` |

预期 RR 沿用首次一致性读建立的快照，RC 在第二次一致性读时取得新的快照。若初值、有效隔离级别、连接身份、B 的更新与提交顺序均有证据且第二次读取偏离预期，保留真实结果并追查。提交回执缺失、连接重建或受影响行数不符属于取证或执行异常，保留 SQL 和错误后定位原因。[MySQL 一致性非锁定读](https://dev.mysql.com/doc/refman/8.4/en/innodb-consistent-read.html) · [InnoDB 隔离级别](https://dev.mysql.com/doc/refman/8.4/en/innodb-transaction-isolation-levels.html)

## 复跑与边界

用 `make up / seed / run / reset / down` 执行。记录服务端版本、镜像摘要、容器 ID、实例 UUID、原始 SQL、角色与连接号、客户端响应及两组读数。确认首跑前无实验库。`reset` 仅移除 `lab_mysql_04`，确认库数量为零、实例 UUID 不变，再 `seed` 和 `run`。独立审核从新容器和不同 UUID 的实例完成同样两轮。要求读数、受影响行数和事务顺序一致，允许连接号与耗时变化。`down` 后核查项目容器、网络、卷和端口均已释放。

结论覆盖 MySQL 8.4.13 InnoDB 单表主键等值条件下的普通一致性读。排查事务内重复读到旧值时，先核对连接、隔离级别、首次读取和写事务提交的时点。锁定读、读取自身修改、范围插入、幻读与长快照导致的历史版本保留需要各自验证。
