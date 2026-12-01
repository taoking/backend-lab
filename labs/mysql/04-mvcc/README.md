# MySQL 04 · MVCC 与事务可见性

一笔订单被另一事务更新并提交后，为什么当前事务再查仍可能读到旧版本？本题用同一条主键查询，对照 `REPEATABLE READ`（RR）和 `READ COMMITTED`（RC）的可见性。[运行前设计](design.md)

## 环境配置

需要 Docker Compose、Make 和 Python 3。实验复用固定镜像摘要的 MySQL 8.4.13 [共享编排](../_env/compose.yaml)，项目为 `lab-mysql`，宿主机地址为 `127.0.0.1:13306`。共享实例限制为 1 CPU、1280 MiB 内存、640 MiB 数据目录 tmpfs 和 64 MiB InnoDB 缓冲池。实验通过容器内 Unix socket 使用自带的 `mysql` CLI，`make up` 在健康检查后用同样的客户端查询服务器版本、实例 UUID 和本题库数量。

## 测试代码

[种子 SQL](seed.sql)建立 InnoDB 表 `lab_mysql_04.orders`，初始数据为 `(id, version_no) = (1, 0)`。[编排脚本](mvcc.py)用 Python 标准库管理两个 `mysql` CLI 连接。两组都恢复并核对同一份初始数据，B 固定为 RR。脚本回读两个会话的隔离级别、连接号和实例 UUID，并禁止客户端自动重连。

1. A 开启事务，执行 `SELECT version_no FROM lab_mysql_04.orders WHERE id = 1`。
2. A 收到 SQL 完成回执后，B 开启事务，将同一行的版本更新为 `1`，核对 `ROW_COUNT()` 为 `1`，然后提交。
3. 收到 B 的提交回执后，A 在原事务中执行同一查询。A 随后提交，在同一连接再执行一次查询。

CLI 依序执行 SQL，脚本用后续标记确认当前命令已完成。组间只切换 A 的隔离级别，三个读取步骤的 SQL 相同。

## 运行命令

仅在独占 `lab-mysql` 的窗口内，从本目录执行。首跑前本题库数量应为 `0`，复位后本题库数量应为 `0` 且实例 UUID 与启动时相同。出现异常时可先保存输出，再运行 `make down` 释放本次临时实例。

```sh
docker compose -p lab-mysql -f ../_env/compose.yaml ps -a
make up
make seed
make run
make reset
make seed
make run
make down
```

## 预期现象

| A 的隔离级别 | 事务内第一次读取 | B 提交后 A 在原事务内读取 | A 提交后读取 |
| --- | --- | --- | --- |
| RR | `0` | `0` | `1` |
| RC | `0` | `1` | `1` |

RR 的普通一致性读沿用第一次读取建立的快照，RC 的每次一致性读取得新的快照。各组都等 B 成功提交后才发出 A 的第二次查询，B 应恰好更新一行。若读数偏离预期，可用原始 SQL 和客户端回执排查。[MySQL 一致性非锁定读](https://dev.mysql.com/doc/refman/8.4/en/innodb-consistent-read.html)

## 真实运行结果

2026-12-01（新加坡时间），`mysql-04-executor` 在实现提交 `503a97c` 上使用 MySQL 8.4.13 / aarch64 执行。首跑前实验库数量为 `0`。复位后数量也为 `0`，首跑与重跑的服务端 UUID 均为 `ac6dbb93-ed6f-11f1-84a7-dee145a5e01f`。两个会话的连接号不同，每组中 A 的连接号在第二次读取后保持一致。[环境](results/executor-01/environment.txt) · [首跑](results/executor-01/fresh.txt) · [复位重跑](results/executor-01/after-reset.txt)

| A 的隔离级别 | 首跑的两次事务内读取 | 复位重跑的两次事务内读取 | 两轮 A 提交后读取 |
| --- | --- | --- | --- |
| RR | `0 → 0` | `0 → 0` | `1` |
| RC | `0 → 1` | `0 → 1` | `1` |

两轮的每组均先收到 B 更新影响一行的结果和 B 提交回执，再发出 A 的第二次查询。`up → seed → run → reset → seed → run → down` 七次调用退出码均为 `0`。清理后按项目标签查询容器、网络、卷为空，`127.0.0.1:13306` 可绑定。日志保存命令、输出与退出码，去掉 Docker 状态行的行末空格。[首跑](results/executor-01/fresh.txt) · [复位重跑](results/executor-01/after-reset.txt) · [清理](results/executor-01/cleanup.txt)

## 原理分析

在这组普通一致性读中，A 的 RR 快照始于第一次查询。B 后来提交的版本在 A 原事务的快照中不可见，A 第二次仍读到 `0`。RC 为第二次查询取得新快照，彼时 B 已提交，故读到 `1`。A 提交以后，两组在同一连接重新发出查询均读到 `1`，与原事务边界结束后的可见性一致。[首跑中的事务顺序和读数](results/executor-01/fresh.txt) · [InnoDB 隔离级别](https://dev.mysql.com/doc/refman/8.4/en/innodb-transaction-isolation-levels.html)

排查业务事务内重复读到旧值时，可先核对真实连接、会话隔离级别、第一次读取和另一事务的提交时点。本题使用两个连接、同一实例、单行主键等值查询。锁定读、事务内自身写入和范围插入的可见性需要分别验证。[复位重跑](results/executor-01/after-reset.txt) · [实验边界](design.md#复跑与边界)

## 面试要点

- **同一个事务里，两次普通查询能不能读到不同版本？** 本题 RR 的两次读取为 `0 → 0`，RC 为 `0 → 1`。第二次查询前，另一事务已经提交。[对照输出](results/executor-01/fresh.txt)
- **RR 的快照何时建立？** 按 MySQL 手册，普通 `START TRANSACTION` 下由第一次一致性读建立。排查时要分别核对事务开始和第一次读取。实验固定第一次读取早于 B 提交，快照建立时点可再用其他时序单独对照。[SQL 顺序](results/executor-01/fresh.txt) · [MySQL 一致性非锁定读](https://dev.mysql.com/doc/refman/8.4/en/innodb-consistent-read.html)
- **必须换连接才能看到更新吗？** 本题 A 提交原事务后，在同一连接再发出查询就读到了 `1`。[提交后读取](results/executor-01/after-reset.txt)

## 独立交接

已归档[实施者原始输出](results/executor-01/environment.txt)及[方向事件](../plan.md)，可用新 `lab-mysql` 实例独立复跑。
