# MySQL 05 · 锁等待与死锁 · 运行前设计

两个订单调整事务更新同一批记录时，怎样区分等待另一个事务提交和循环等待？用户确认用 Python 标准库编排 `mysql` CLI，以相同更新顺序为基线，反转事务 B 的更新顺序为对照。用第三个只观测的会话记录依赖关系和死锁诊断。

## 固定环境与输入

- 复用[共享编排](../_env/compose.yaml)中固定摘要的 MySQL 8.4.13，项目为 `lab-mysql`，绑定 `127.0.0.1:13306`。沿用 1 CPU、1280 MiB 容器内存、640 MiB 数据目录 tmpfs 和 64 MiB InnoDB 缓冲池。使用本题内的 Compose 覆盖启用 Performance Schema，通过容器内 Unix socket 运行 CLI。启动时验证实际 `@@performance_schema = 1` 和 `@@innodb_deadlock_detect = 1`。[Performance Schema 启动设置](https://dev.mysql.com/doc/refman/8.4/en/performance-schema-startup-configuration.html)
- 使用 `lab_mysql_05.orders`，InnoDB，`id INT NOT NULL PRIMARY KEY`、`amount INT NOT NULL`，初始两行 `(1, 0)`、`(2, 0)`。没有额外索引、触发器或外键。每组开始前恢复并读取初始值。
- A、B 使用相同的 `REPEATABLE READ`、显式事务、会话级 `innodb_lock_wait_timeout = 30`。按主键逐行执行 `UPDATE orders SET amount = amount + N WHERE id = K`。A 的 `N` 固定为 1，B 的 `N` 固定为 10，两组各自的事务大小、语句、资源设置和种子一致。

## 变量与判据

| 组别 | A 的主键顺序 | B 的主键顺序 | 预期证据 |
| --- | --- | --- | --- |
| 同序 | `1 → 2` | `1 → 2` | B 等待 A 持有的主键 1 记录锁。A 更新第二行并提交后，B 继续且也能提交。最终两行均为 11。 |
| 逆序 | `1 → 2` | `2 → 1` | A 等待 B 持有的主键 2 记录锁，随后 B 请求 A 持有的主键 1。一个事务收到 `1213`（SQLSTATE `40001`），另一个事务完成两行更新并提交。若 A 提交，两行均为 1。若 B 提交，两行均为 10。 |

两组均先等 A 的第一笔更新成功，再发出 B 的第一笔更新。脚本等待 B 的更新完成或观测到 B 被 A 阻塞，随后发出 A 的第二笔更新。若 A 更新成功则提交 A，等待 B 完成第一笔更新，再发出 B 的第二笔更新。若 A 被 B 阻塞，发出 B 的第二笔更新以形成交叉依赖。用客户端语句完成标记和数据库中的等待关系推进，所有轮询和客户端等待都有上限。逆序组捕获错误后记录正在等待的一方恢复执行及存活事务提交。采集最终值前无需对受害事务显式 `ROLLBACK`，用其首笔更新也未出现在最终值验证整笔事务被回滚。

用 `performance_schema.data_lock_waits` 关联 `data_locks`，保存请求方与阻塞方的会话标识、锁定主键、表和锁模式。记录 A、B 的 `CONNECTION_ID()`，通过 Performance Schema 的线程映射辨认角色。绑定到本组的两个会话和本题表。逆序组等待检测通常会很快解除，循环依赖以即时捕获的 `SHOW ENGINE INNODB STATUS` 中 `LATEST DETECTED DEADLOCK` 为证据，结合实际发出的两条 UPDATE、事务或连接标识和 `1213` 归因。复位同实例可能保留上一轮死锁报告，取证时以本组连接和 SQL 对应的新报告为准。[等待关系表](https://dev.mysql.com/doc/refman/8.4/en/performance-schema-data-lock-waits-table.html) · [InnoDB 死锁示例](https://dev.mysql.com/doc/refman/8.4/en/innodb-deadlock-example.html)

若观察到 `1205`、未找到预期等待边、逆序组双提交、结果与实际提交者不一致，或缺少本轮对应的死锁报告，保留原始 SQL、错误和诊断，区分假设落空与调度或采样失败。允许跨轮变化的指标包括实例 UUID、连接号、锁 ID、等待耗时和死锁受害者。

## 复跑与边界

通过 `make up / seed / run / reset / down` 执行。记录精确版本、镜像摘要、容器 ID、服务端 UUID、配置、初始行、事务步骤与结果、等待快照、原始死锁报告和最终行。空实例首跑前确认库不存在。`reset` 只移除 `lab_mysql_05`，验证库已清空且 UUID 保持不变，再 `seed` 和 `run`。审核员在新容器和新 UUID 下独立执行完整两轮。`down` 后核查本项目容器、网络、卷及 `13306` 均已释放。

本题验证两条按主键更新的 InnoDB 记录锁与事务回滚。生产排查可用等待快照识别阻塞方向、用死锁报告还原更新顺序。范围扫描、间隙锁、外键、元数据锁、长事务下的锁等待时长与业务重试策略需要各自验证。
