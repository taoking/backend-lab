# MySQL 04 独立审核

审核员 `mysql-04-auditor` 于 2026-12-01 在 `lab/mysql-04-mvcc` 审核提交 `1ac7c0d`。Makefile、种子与编排脚本与实施提交 `503a97c` 一致，预注册设计与共享 Compose 和确认提交 `118185d` 一致。[设计](../design.md) · [实验说明](../README.md) · [审核环境](auditor-01/environment.txt)

decision PASS

## 静态审查

| 项目 | 核对结果 |
| --- | --- |
| 输入与对照变量 | 两组使用相同的 InnoDB 表、主键 `1` 和读写 SQL，B 在每组开始时恢复并检查唯一一行 `(1, 0)`。A、B 回读的实例 UUID 相同、连接号不同。两组的 B 均为 RR，A 分别为 RR 和 RC。两组的读写顺序由同一函数编排。[种子 SQL](../seed.sql) · [对照代码](../mvcc.py#L80) |
| 编排与事务边界 | 脚本启动两个 `mysql` CLI 并关闭自动重连。每批语句后发出带固定标记的查询，以返回的标记作为完成回执。A 首次读到 `0` 后，B 才开启更新事务，紧接 `UPDATE` 的 `ROW_COUNT()` 核对一行。B 提交回执到达后，A 在同一事务执行第二次读取并核对连接号，之后才提交并再读。[客户端回执](../mvcc.py#L25) · [事务顺序](../mvcc.py#L99) |
| 入口与隔离 | 五个 Make 入口分别负责启动、种子、运行、复位和关闭。启动探针和实验客户端均用容器内 Unix socket。`reset` 只删除 `lab_mysql_04`，并在同一运行实例查询剩余库数量和 UUID。[运行入口](../Makefile) |
| 原理与边界 | 日志可验证同一读事务中，B 提交后 RR 仍见 `0`，RC 已见 `1`。RR 首次一致性读建立快照、RC 每次一致性读取新快照是官方手册对该现象的解释。本题固定首次读在 B 提交前，快照的确切创建时点需要变化 `START TRANSACTION` 到首次读取之间的写入时序来验证。范围限于 8.4.13 / aarch64、InnoDB 单行主键和普通 `SELECT`。[首跑原始输出](auditor-01/fresh.txt) · [实验边界](../design.md#复跑与边界) · [MySQL 8.4 一致性非锁定读](https://dev.mysql.com/doc/refman/8.4/en/innodb-consistent-read.html) |

## 独立复跑

从空 `lab-mysql` 项目执行 `make up → make seed → make run → make reset → make seed → make run → make down`，七次调用均退出 `0`。实际 MySQL 为 8.4.13 / aarch64，镜像摘要与实施批一致。审核容器 `79823347103b`、实例 UUID `3bdea2f1-ed70-11f1-a915-7ed070e03bc9`，实施容器 `613c3d5e4591`、实例 UUID `ac6dbb93-ed6f-11f1-84a7-dee145a5e01f`。审核首跑前实验库数为 `0`，复位后为 `0`，复位前后 UUID 一致。[审核环境](auditor-01/environment.txt) · [实施环境](executor-01/environment.txt) · [复位重跑](auditor-01/after-reset.txt)

| A 的隔离级别 | 审核首跑的事务内读数 | 审核复位后的事务内读数 | 两轮 A 提交后同一连接读取 |
| --- | --- | --- | --- |
| RR | `0 → 0` | `0 → 0` | `1` |
| RC | `0 → 1` | `0 → 1` | `1` |

逐组核对实施与审核共八组原始日志。每组先由 A 读到 `0`，再由 B 更新一行并提交，随后 A 在原事务和原连接执行第二次读取。两批的同隔离级别读数、更新行数与语句及回执顺序一致。日志保留命令、输出和退出码，Compose 状态行去除行末空白。[审核首跑](auditor-01/fresh.txt) · [跨批核对](auditor-01/verification.txt)

清理后 Compose 项目无容器，按项目标签查询的容器、网络和卷列表均为空，`127.0.0.1:13306` 可绑定。[清理日志](auditor-01/cleanup.txt)
