# MySQL 06 独立审核

2026-12-02（新加坡时间），审核员 `mysql-06-auditor`。受审提交为 `f2e3642`，设计和共享环境与 `4206f58` 一致，执行入口、覆盖配置、种子与编排脚本与 `70a4107` 一致。[设计](../design.md) · [实施记录](../README.md#真实运行结果)

decision PASS

## 静态审查

| 核对项 | 判断 |
| --- | --- |
| 对照变量 | 两组调用同一编排函数，仅切换 A 的隔离级别。B 固定 RR，双方均使用显式事务和 30 秒会话锁等待上限。每组重新创建会话，先确认同样的 1,000 行种子及键 115 缺失，再以同一 SQL 核对 `PRIMARY` 范围访问和锁定读返回的 `100, 110, 120`。[种子](../seed.sql) · [编排](../gap_locks.py) |
| 等待与提交证据 | 用独立观测会话按引擎、锁 ID、A/B 连接号、实验表及 `PRIMARY` 索引关联等待边，记录双方状态、模式及锁键。客户端用同一连接的后置 SQL 作为完成回执。编排在数据库出现 B→A 等待边或 B 返回 INSERT 成功回执后才决定提交顺序，轮询间隔仅限制查询频率。[编排](../gap_locks.py) · [等待关系表](https://dev.mysql.com/doc/refman/8.4/en/performance-schema-data-lock-waits-table.html) |
| 五步入口与资源 | `up` 经 Unix socket 检验就绪及 Performance Schema，`reset` 只删除本实验库，`down` 使用本方向项目名与两份 Compose 文件移除临时资源。实验独占 `lab-mysql` 项目和宿主端口 13306，使用共享镜像摘要与本题局部覆盖。[运行命令](../README.md#运行命令) · [Makefile](../Makefile) · [覆盖配置](../compose.yaml) |
| 原理与边界 | 结合锁类型、后继键 120 和实际 INSERT，RR 样本支持 A 在 120 上持有的临键锁阻止插入 115。RC 样本中 A 的 `X,REC_NOT_GAP` 和 B 的提交回执共同支撑结论，零行等待快照只描述采样当时。结果覆盖当前版本、主键范围锁定读与 115 所在间隙。区间端点、唯一精确查找、二级索引、外键与重复键检查需要各自的对照。[实验原理](../README.md#原理分析) · [InnoDB 锁](https://dev.mysql.com/doc/refman/8.4/en/innodb-locking.html) · [事务隔离级别](https://dev.mysql.com/doc/refman/8.4/en/innodb-transaction-isolation-levels.html) |

## 独立复跑

开工时 `lab-mysql` 的容器、网络、卷为空，宿主端口 13306 可绑定，`lab-redis` 容器为空。按 README 运行 `make up`、`make seed`、`make run`、`make reset`、`make seed`、`make run`、`make down`，七次调用均退出 0。审核两轮用同一新实例，启动时实验库数量为 0，复位后再次为 0。审核与实施均用相同镜像摘要、MySQL 8.4.13 / aarch64 和已启用的 Performance Schema。审核 UUID 为 `539fc11f-eda2-11f1-aba1-227df99bd823`，实施 UUID 为 `cc649006-eda1-11f1-b6b9-e6b2aa4788e1`，容器 ID 也不同。[审核环境](auditor-01/environment.txt) · [实施环境](executor-02/environment.txt) · [审核首跑](auditor-01/fresh.txt) · [审核复位](auditor-01/after-reset.txt)

| A 的隔离级别 | 独立观察及与实施结果对照 |
| --- | --- |
| RR | 首跑 B(13) 等 A(15)，复位 B(22) 等 A(24)。两轮均在 `PRIMARY` 的 `LOCK_DATA=120` 捕捉到 B 的 `X,GAP,INSERT_INTENTION / WAITING` 及 A 的 `X / GRANTED`。A 的 COMMIT 回执先于 B 的 INSERT 回执，随后 B 提交。两轮与实施结果一致。[首跑等待边](auditor-01/fresh.txt#L99) · [复位等待边](auditor-01/after-reset.txt#L92) |
| RC | 首跑 A(18)、复位 A(27) 均持有 100、110、120 的 `X,REC_NOT_GAP / GRANTED`。B 的 INSERT 回执先于其 COMMIT，随后观测会话读到 `(115, 1)`，再由 A 提交。采样无 B→A 等待边。两轮与实施结果一致。[首跑提交序列](auditor-01/fresh.txt#L213) · [复位提交序列](auditor-01/after-reset.txt#L206) |

四轮的每组均通过主键计划、等待模式与提交回执顺序的逐项核对。两组最终均得到 `(115, 1)`，表共 1,001 行；每组结束后删除该行。实施首批在服务就绪后发生外层脚本输入中断，已经单独归档。审核的完整批次使用独立 Bash 文件和空标准输入，证据保留在本轮目录。审核结束后再次核对 `lab-mysql` 容器、网络和卷为空，端口可绑定，并已交还资源窗口。[四轮核对](auditor-01/verification.txt) · [实施首批诊断](executor-01/diagnosis.md) · [审核清理](auditor-01/cleanup.txt)

## 提交前检查

- `bash -n` 检查临时采样脚本通过，五步入口的全部七次调用和清理核验均退出 0。
- `git diff --exit-code` 对设计及共享环境比较 `4206f58..f2e3642`，对运行文件比较 `70a4107..f2e3642`，两次均返回 0。
- Python 核对实施与审核四份原始日志的固定变量、锁与回执顺序，核对通过。[核对输出](auditor-01/verification.txt)
- 原始日志去除 Compose 进度行末尾的空白。`python3 scripts/lab.py --base f2e3642` 通过，显示本题为 `AUDITED`，`git diff --cached --check` 返回 0。
