# MySQL 06 · 间隙锁与范围插入阻塞

A 对主键范围执行 `SELECT ... FOR UPDATE` 后，B 的新主键插入能否在 A 提交前完成？两组只改变 A 的隔离级别，B 始终使用 `REPEATABLE READ`。[运行前设计](design.md)

## 环境配置

依赖 Docker Compose、Make 和 Python 3.9+。Python 仅使用标准库。[共享编排](../_env/compose.yaml)锁定 MySQL 8.4.13 镜像摘要，限定 1 CPU、1280 MiB 内存、640 MiB 数据目录 tmpfs 和 64 MiB InnoDB 缓冲池，宿主机监听 `127.0.0.1:13306`。[本题覆盖配置](compose.yaml)启用 Performance Schema。`make up` 通过容器内 Unix socket 执行就绪查询，并检查 Performance Schema 已启用。

## 测试代码

[种子 SQL](seed.sql)建立 `lab_mysql_06.orders`，写入 1,000 行固定数据。主键从 10 到 10000，步长为 10，`amount` 均为 0。[编排脚本](gap_locks.py)使用三个独立的 `mysql` CLI 会话完成以下步骤。

1. 观察会话核对种子和目标键 `115` 不存在。A 记录 EXPLAIN，再在显式事务内以 `PRIMARY` 范围锁定读 `[100, 130)`，取得 `100, 110, 120`。
2. A 的锁定读返回后，B 在显式事务内插入 `(115, 1)`。运行器等待两个事件中的一个发生。若观察会话看到 B 等待 A，则先提交 A，再收取 B 的 INSERT 回执并提交 B。若 B 的 INSERT 先完成，则在 A 的事务打开期间采集锁快照、提交 B 并核对新行，再提交 A。
3. 观察会话核对最终数据，B 在事务外清除插入记录。两组各自建立新会话。SQL 完成标记和数据库等待边决定事务顺序，轮询间隔仅用于限制取样频率。

## 运行命令

在本目录执行。先确认 `lab-mysql` 项目为空且端口 `13306` 空闲。本题和其他 MySQL 实验共用该 Compose 项目。

```sh
docker compose -p lab-mysql -f ../_env/compose.yaml -f compose.yaml ps -a
make up
make seed
make run
make reset
make seed
make run
make down
```

空实例启动时 `existing_lab_schema` 应为 `0`。`reset` 删除本题库 `lab_mysql_06`，要求 `remaining_schema` 为 `0` 且服务器 UUID 与启动时一致。若命令失败，保存当前输出，再执行 `make down`。它会移除独占项目的容器、网络和临时数据。

## 预期现象

- A 用 `REPEATABLE READ` 时，预期 B 请求的插入意向锁在主键索引上等待 A。A 提交后，B 完成 INSERT 并提交。
- A 用 `READ COMMITTED` 时，预期 A 持有扫描命中的记录锁，B 能在 A 提交前完成 INSERT 并提交。
- 两组最终都应新增一行 `(115, 1)`。用提交顺序和锁状态判断差别。

## 真实运行结果

2026-12-02，`mysql-06-executor` 在 `96b8a4a` 上运行实施提交 `70a4107` 的代码。实测 MySQL 8.4.13 / aarch64，Docker 29.4.2、Compose v5.1.3、Python 3.14.6。空实例实验库数量为 0，复位后数量也为 0，两轮服务器 UUID 一致。两轮中，两组锁定读都通过 `PRIMARY` 做 `range` 访问，都返回 `100, 110, 120`。[环境](results/executor-02/environment.txt) · [空实例首跑](results/executor-02/fresh.txt) · [同实例复位重跑](results/executor-02/after-reset.txt)

| A 的隔离级别 | 两轮均观测到的锁与提交顺序 | 最终行 |
| --- | --- | --- |
| `REPEATABLE READ` | B → A。B 在 `PRIMARY` 上以 `X,GAP,INSERT_INTENTION` 请求 120 前的间隙，请求为 `WAITING`。A 在 120 上的 `X` 锁为 `GRANTED`。A 提交后，B 完成 INSERT 并提交。 | `(115, 1)` |
| `READ COMMITTED` | A 在 100、110、120 上仍持有 `X,REC_NOT_GAP`，采样未发现 B → A。B 完成 INSERT 并提交后，观察会话在 A 提交前读到 `(115, 1)`。 | `(115, 1)` |

首批取证在就绪后中断并清理。隔离外层脚本的标准输入后，在新空实例完成两轮。有效窗口首尾无 Redis 实验容器，Docker 事件窗口只记录到本题容器启停。有效批次 `down` 后项目容器、网络、卷均为空，`127.0.0.1:13306` 可绑定。[首批诊断](results/executor-01/diagnosis.md) · [有效批 Docker 事件](results/executor-02/docker-window.txt) · [有效批清理](results/executor-02/cleanup.txt)

## 原理分析

主键 115 初始不存在，插入位置处于 `(110, 120)`。RR 组 A 在 120 上的临键锁包含记录与之前的间隙 `(110, 120]`。B 的 INSERT 请求在 120 前的间隙等待，所以两端的 `LOCK_DATA` 都显示索引后继记录 120。RC 组中 `X,REC_NOT_GAP` 只覆盖索引记录，仍允许 B 在两个已有键之间插入。B 的提交回执和随后从独立会话读到的新行，证明 A 的事务保持打开期间插入已提交。[等待快照与提交回执](results/executor-02/fresh.txt) · [InnoDB 锁](https://dev.mysql.com/doc/refman/8.4/en/innodb-locking.html) · [事务隔离级别](https://dev.mysql.com/doc/refman/8.4/en/innodb-transaction-isolation-levels.html)

排查范围内插入卡住时，可先关联 `data_lock_waits` 与 `data_locks`，通过 `threads` 的连接号定位应用事务，随后核对阻塞方 SQL、隔离级别、索引访问路径和事务提交位置。锁数量和范围与扫描到的索引位置有关。实验结论限定于 MySQL 8.4.13 的 InnoDB 主键范围锁定读、所测区间内部间隙和新键 115。普通一致性读、唯一精确查找、范围边界与二级索引需要各自的对照。外键和重复键检查在 RC 下仍可能使用间隙锁。本实验以锁关系和回执判定，不测性能。[复位轮证据](results/executor-02/after-reset.txt) · [等待关系表](https://dev.mysql.com/doc/refman/8.4/en/performance-schema-data-lock-waits-table.html) · [事务隔离级别](https://dev.mysql.com/doc/refman/8.4/en/innodb-transaction-isolation-levels.html)

## 面试要点

- **同一条主键范围 `FOR UPDATE` 为何在 RR 下挡住范围内的 INSERT？** 本题 A 在 120 上的临键锁覆盖前面的间隙。B 要插入 115，先请求插入意向锁，等 A 提交后才恢复。[RR 等待和提交回执](results/executor-02/fresh.txt)
- **RC 下 A 还持有哪些锁？** 观察会话读到 100、110、120 的 `X,REC_NOT_GAP`。B 仍能插入 115 并提交，且在 A 提交前已由第三会话读到。[RC 锁快照和提交回执](results/executor-02/fresh.txt)
- **等待行的 `LOCK_DATA=120` 应如何解读？** 120 是插入位置之后的已有索引记录。结合 B 的 SQL 和 `X,GAP,INSERT_INTENTION` 可定位到 120 之前要插入的 115。[复位轮锁与 SQL](results/executor-02/after-reset.txt)

## 独立交接

执行、独立复跑与验收遵循[实验流转](../../../governance/workflow.md)，进度和证据见[方向任务计划](../plan.md)。
