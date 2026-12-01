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

等待独占 Docker 窗口。原始运行证据待采集。

## 原理分析

预注册的解释是 `REPEATABLE READ` 范围锁定读会用间隙锁或临键锁覆盖扫描到的索引间隙。`READ COMMITTED` 的锁定读通常只锁索引记录，外键和重复键检查仍可能用到间隙锁。按实际锁模式及提交回执验证本例。[InnoDB 锁](https://dev.mysql.com/doc/refman/8.4/en/innodb-locking.html) · [事务隔离级别](https://dev.mysql.com/doc/refman/8.4/en/innodb-transaction-isolation-levels.html)

## 面试要点

本题用于回答主键范围锁定读如何影响其他事务插入新主键。可口述结论和证据待实跑后填写。

## 独立交接

执行、独立复跑与验收遵循[实验流转](../../../governance/workflow.md)，进度和证据见[方向任务计划](../plan.md)。
