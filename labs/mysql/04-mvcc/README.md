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

RR 的普通一致性读沿用第一次读取建立的快照，RC 的每次一致性读取得新的快照。实验固定 B 的实测提交顺序与受影响行数。若第二次读数偏离预期，可用原始 SQL 和客户端回执排查。[MySQL 一致性非锁定读](https://dev.mysql.com/doc/refman/8.4/en/innodb-consistent-read.html)
