# MySQL 06 · 间隙锁与范围插入阻塞 · 运行前设计

一个事务锁定读取主键范围后，另一事务能否将新记录插入范围内？按用户确认的方案，沿用 Python 标准库编排 `mysql` CLI，用两个显式事务和第三个观察会话。两组只改变执行锁定读的 A 的事务隔离级别。

## 固定环境与输入

- 沿用[共享编排](../_env/compose.yaml)固定摘要的 MySQL 8.4.13，Compose 项目 `lab-mysql`，宿主端口 `127.0.0.1:13306`，1 CPU、1280 MiB 内存、640 MiB 数据目录 tmpfs、64 MiB InnoDB 缓冲池。通过本题内的 Compose 覆盖启用 Performance Schema，通过容器内 Unix socket 执行 CLI 和就绪探针。记录镜像、架构、服务端版本、实例标识及 `@@performance_schema`。
- 表 `lab_mysql_06.orders` 使用 InnoDB、`id INT NOT NULL PRIMARY KEY` 和 `amount INT NOT NULL`。固定 1,000 行，主键 10 到 10000、步长 10，`amount` 为 0。无二级索引、外键、触发器和自增。每组核对初始总行数、区间键和不存在的 115，独立开始事务。
- A 在事务内执行 `SELECT id FROM orders FORCE INDEX (PRIMARY) WHERE id >= 100 AND id < 130 ORDER BY id FOR UPDATE`。保留两组相同 SQL 的 EXPLAIN，验证主键范围访问和返回 `100, 110, 120`。B 固定使用 `REPEATABLE READ`，两组均执行 `INSERT INTO orders (id, amount) VALUES (115, 1)`。A、B 均使用固定的会话级 `innodb_lock_wait_timeout = 30`。

## 变量与判据

| 组别 | A 的隔离级别 | 预期证据 |
| --- | --- | --- |
| 基线 | `REPEATABLE READ` | A 锁定读结束后仍保持事务打开。第三会话看到 B 请求的插入意向锁等待 A 在 `PRIMARY` 的锁。A 提交后，B 才完成插入并提交。 |
| 对照 | `READ COMMITTED` | A 同样完成锁定读并保持事务打开。B 在此期间完成插入和提交，随后 A 才提交。观察会话记录 A 的已授予记录锁和两会话间无等待边的采样。 |

取得 A 的锁定读完成标记后启动 B 的 INSERT。两组使用相同的观察逻辑等待确定事件。若观察到 B → A 的锁等待，记录等待证据，然后提交 A，等 B 的 INSERT 成功后提交 B。若 B 的 INSERT 先完成，则在 A 保持打开期间取样、提交 B 并确认，再提交 A。客户端以 SQL 执行后的完成标记、数据库的等待边和最终查询推动步骤。轮询及客户端等待均有超时，超时作为异常保留现场。

用 `performance_schema.data_lock_waits` 与 `data_locks`、`threads` 关联，通过实际 `CONNECTION_ID()`、表和索引锁定本次参与的事务，保存请求与阻塞双方的锁类型、状态、模式及 `LOCK_DATA`。预期 RR 等待锚定下一条已有主键 120，结合种子证明 115 位于 `(110, 120)`。RC 的关键证据是 A 提交前 B 已完成 INSERT 并提交。提交后从观察会话核对仅新增一行 `(115, 1)`，清理该行再运行下一组。[InnoDB 锁](https://dev.mysql.com/doc/refman/8.4/en/innodb-locking.html) · [事务隔离级别](https://dev.mysql.com/doc/refman/8.4/en/innodb-transaction-isolation-levels.html) · [等待关系表](https://dev.mysql.com/doc/refman/8.4/en/performance-schema-data-lock-waits-table.html)

如果 RR 下 B 在 A 提交前便成功，或 RC 下捕捉到 B 等待 A 的本表主键锁，在初始数据、访问路径和会话顺序均正确的前提下推翻相应预期。保留原始日志和锁样本。若记录显示访问路径或执行顺序偏离设计，先诊断环境或脚本。

## 复跑口径与适用范围

实施与独立审核均从干净实例首跑，并在各自实例复位后重跑。比较服务端版本、种子和计划核验、等待方向与锁语义、完成与提交顺序、最终行。连接号、事务号、物理锁 ID、采样次数和耗时允许变化。结论限定在本版本 InnoDB 主键范围锁定读和同一间隙内的全新键。本题不测普通一致性读、唯一精确查找、范围边界、二级索引、重复键与外键检查。
