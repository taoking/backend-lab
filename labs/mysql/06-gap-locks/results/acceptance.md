# MySQL 06 验收书

2026-12-02（新加坡时间），统筹者 `coordinator` 签收。设计、实施、独立审核分别由 `mysql-06-owner`、`mysql-06-executor`、`mysql-06-auditor` 签署。审核提交为 `df19337`。

decision PASS

| 门禁 | 验收判断及证据 |
| --- | --- |
| 1 选题与假设 | 用户确认推进已讨论的主键范围实验，沿用 Python 标准库和 `mysql` CLI，只切换 A 的事务隔离级别。提交 `4206f58` 在实跑前登记假设和证伪条件。[设计](../design.md) |
| 2 环境与版本 | 实施及审核使用相同固定镜像摘要，实测 MySQL 8.4.13 / aarch64，Performance Schema 已开启，InnoDB 缓冲池为 64 MiB。[实施环境](executor-02/environment.txt) · [审核环境](auditor-01/environment.txt) |
| 3 实现与命令 | README 提供可执行的五步 Make 入口以及容器内 Unix socket 就绪检查。运行文件与实施提交 `70a4107` 一致。[运行命令](../README.md#运行命令) · [Makefile](../Makefile) |
| 4 事前预期 | 预先定义 RR 等待边和 A 先提交，RC 由 B 在 A 的事务打开时提交，两组最终均新增 `(115, 1)`。[变量与判据](../design.md#变量与判据) |
| 5 真实原始证据 | 四轮保存 SQL、计划、连接号、锁快照、提交回执和最终行。首次实施取证在就绪后中断并清理，独立留档。[实施首跑](executor-02/fresh.txt) · [实施复位](executor-02/after-reset.txt) · [审核首跑](auditor-01/fresh.txt) · [审核复位](auditor-01/after-reset.txt) · [首批诊断](executor-01/diagnosis.md) |
| 6 原理分析 | RR 的等待边连接 B 在索引后继 120 前的插入意向锁和 A 在 120 上的临键锁。RC 中 A 持有三条记录锁，B 提交后第三会话在 A 提交前读到 `(115, 1)`。[实验原理](../README.md#原理分析) · [四轮核对](auditor-01/verification.txt) |
| 7 变量控制 | 1,000 行种子、A 的锁定读及 `PRIMARY range` 路径、B 的 RR 与 INSERT、锁等待超时及推进逻辑均固定。组间唯一改变 A 的隔离级别。[脚本](../gap_locks.py) · [静态审查](audit-01.md#静态审查) |
| 8 局限与版本 | 结论覆盖该版本 InnoDB 主键范围锁定读和 115 所在的间隙。范围端点、二级索引、普通一致性读、外键与重复键检查需要单独对照。连接编号和取样次数允许变化。[复跑口径](../design.md#复跑口径与适用范围) |
| 9 静态代码与原理审查 | 独立审核员核对实现、取证逻辑和原理，签署通过。[审核报告](audit-01.md) |
| 10 干净环境独立复跑 | 实施与审核使用不同的容器 ID 和服务器 UUID，各自的首跑前和复位后实验库均为空，批内 UUID 一致。两批各执行七次 Make 调用，均成功，统筹复核容器、网络和卷为空且端口可绑定。[独立复跑](audit-01.md#独立复跑) · [实施清理](executor-02/cleanup.txt) · [审核清理](auditor-01/cleanup.txt) |
| 11 工程迁移与面试 | 从等待边找阻塞连接，结合主键、锁模式和实际 SQL 定位插入的间隙。区分 RC 仍持有的记录锁和 B 可先提交的可观察结果。[面试要点](../README.md#面试要点) |

签收前 `python3 scripts/lab.py --base 43bd1a8` 显示 `AUDITED`，历史事件及证据校验通过。三次 `git diff --exit-code` 对照确认预注册设计与共享编排、实验运行文件、实施原始证据均与对应提交一致。以下指纹绑定设计、实现、共享环境和两批原始证据。

sha256 6bfce52a685271c9257c7e1d5af8518ca65d3c842de182f3b57549f0125cb477
