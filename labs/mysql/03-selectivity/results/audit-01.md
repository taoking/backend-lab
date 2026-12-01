# MySQL 03 独立审核

2026-12-01（新加坡时间），独立审核员 `mysql-03-auditor`。审核基线为 `lab/mysql-03-selectivity` 的 `bed4de5`，冻结设计为 `3f5bd52`，受测实现为 `56b692d`，作者实测归档为 `b47fcef`。按当前单题单分支规程在同一任务分支使用独立会话和全新数据库实例复跑。[流转规程](../../../../governance/workflow.md)

decision PASS

MySQL 8.4.13 的两轮独立复跑共 16 档次通过输入、执行树和投影核对，并复现作者八档均选用 `idx_order_state` 的结果。0.1% 档符合非覆盖二级索引查找预期。99.9% 档仍选择该路径，预注册的全表扫描预期落空。八个采样点均未观察到路径切换，采样点之间的路径待测。[首轮](auditor-01/fresh.txt) · [复位轮](auditor-01/after-reset.txt) · [独立逐档比对](auditor-01/verification.txt)

## 静态审查

| 核对项 | 证据与判断 |
| --- | --- |
| 对照与输入 | 种子生成主键 1 至 100,000。采样程序以相同 DDL、主键写入顺序及 256 字节 payload 重建八档，只改变状态表达式的阈值。SQL 固定为 `SELECT id, payload FROM lab_mysql_03.orders WHERE order_state = 1`，无索引提示、排序或聚合。[冻结设计](../design.md) · [种子](../seed.sql) · [采样程序](../sample.py) |
| 统计和采样 | 每档通过一个 socket 客户端会话完成固定流程。装载后只执行一次 `ANALYZE TABLE`，保存输入、DDL、索引项、两类 InnoDB 持久统计，再保存传统计划、完整执行树及规范化投影摘要。统计和缓存状态可能变化，实验比较访问路径与查询结果。[采样程序](../sample.py) · [首轮命令与输出](auditor-01/fresh.txt) |
| 运行入口 | Makefile 提供五个入口。健康探针、采样和复位均使用容器内 root socket。复位仅删除实验库，清理指向登记的 `lab-mysql` 项目。Compose 的文档最低版本写为 v2 或更新，实际还需支持 `up --wait --wait-timeout`。本次验证的 Compose v5.1.3 支持两参数。[Makefile](../Makefile) · [共享编排](../../_env/compose.yaml) · [运行环境](auditor-01/environment.txt) |
| 原理与适用范围 | 二级索引包含 `order_state` 和主键 `id`，投影中的 `payload` 需取聚簇记录。传统计划和执行树共同确认访问方式。执行树行数是迭代器输出，候选成本是优化器估算，磁盘 I/O 和线上延迟需另行测量。[作者分析](../README.md#999-档的成本诊断) · [InnoDB 索引](https://dev.mysql.com/doc/refman/8.4/en/innodb-index-types.html) · [EXPLAIN ANALYZE](https://dev.mysql.com/doc/refman/8.4/en/explain.html#explain-analyze) |

## 独立复跑

- 启动前 `lab-mysql` 容器、网络、卷均为空，13306 无监听。新容器 ID 为 `12eab6b60f309f7e31b711a95d217f53860745acc1ca44a2cd72b720989e70c1`，UUID 为 `712cdd10-ed59-11f1-a19e-1e767be5588c`，均与作者实例不同。镜像摘要与固定编排一致，实际为 MySQL 8.4.13 / aarch64、Docker 29.4.2、Compose v5.1.3。容器限制为 1 CPU、1280 MiB 内存、640 MiB 数据目录 tmpfs，MySQL 缓冲池为 64 MiB。[启动环境](auditor-01/environment.txt) · [作者环境](executor-01/environment.txt)
- `make up → seed → run → reset → seed → run → down` 七次调用均退出 0。启动及复位后实验库计数均为 0。两次种子均产出从 1 至 100,000 的 100,000 个主键，两轮采样与复位的 UUID 相同，复位后容器 ID 也未变化。最终项目资源查询为空，13306 无监听。[首轮](auditor-01/fresh.txt) · [复位轮](auditor-01/after-reset.txt) · [清理](auditor-01/cleanup.txt)
- 逐档读取作者与审核员四轮共 32 份采样。总行数为 100,000，状态计数为 `100000-K` 和 `K`，每轮每档 payload 最小及最大长度均为 256 字节，原查询与执行树根节点均输出 `K` 行。审核从命中余数用模逆元 17,679 反推主键、排序并重算 `id<TAB>payload<LF>` 的 SHA-256，全部与四轮原查询输出一致。传统计划为 `ref`，执行树仅有 `Index lookup` 节点，`loops=1`，无独立过滤节点。[独立逐档比对](auditor-01/verification.txt) · [作者首轮](executor-01/fresh.txt) · [作者复位轮](executor-01/after-reset.txt)

| 命中率 | 四轮传统计划及执行树估算 | 四轮根节点实际输出 |
| ---: | ---: | ---: |
| 0.1% | 100 | 100 |
| 1% | 1,000 | 1,000 |
| 5% | 5,000 | 5,000 |
| 10% | 10,000 | 10,000 |
| 20% | 36,858 | 20,000 |
| 40% | 49,104 | 40,000 |
| 80% | 49,104 | 80,000 |
| 99.9% | 49,104 | 99,900 |

四轮最高三档的估算为 49,104，扫描统计的个别值有变化。例如 99.9% 档二级索引的 `n_diff_pfx02` 在审核首跑和复位轮分别为 102,036 和 99,811，访问路径一致。[逐档比对](auditor-01/verification.txt)

## 99.9% 档独立诊断

完成两轮及清理后，另启空实例，以实施代码中的同一套 SQL 单独重建 99.9% 档。该实例 UUID 为 `917831a1-ed59-11f1-9fc6-6eb7dec32181`。传统与执行树计划再次显示 `idx_order_state` 索引查找，估算 49,104 行，实际输出 99,900 行。审核工具在诊断实例另行读取原查询输出并计算投影 SHA-256，指纹与首轮、复位轮及预期一致。[诊断命令、计划与指纹](auditor-01/diagnostic-99900.txt)

| 优化器跟踪阶段 | 候选 | 估算行数 | 成本 | 观察结果 |
| --- | --- | ---: | ---: | --- |
| 最终选路 | 二级索引 `ref` | 输出 49,104 | 6,329.4 | 选择 |
| 最终选路 | 表扫描 `scan` | 扫描 98,209，过滤后输出 49,104 | 10,293.9 | 放弃 |
| 前置范围分析 | 二级索引 `range` | 输出 49,104 | 17,186.7 | 基于成本放弃 |

跟踪的缺失字节与权限标志均为 0，三项候选数据与作者的诊断一致。候选比较说明此处为何选择 `ref`。49,104 的内部估算过程、表扫描实测耗时及不同分布下的切换区间仍待验证。诊断完成后已执行 `make down`，项目资源为空，13306 无监听。[候选原文](auditor-01/diagnostic-99900.txt#L329) · [作者跟踪](executor-01/diagnostic-99900.txt) · [诊断清理](auditor-01/diagnostic-99900.txt#L441) · [MySQL 优化器跟踪](https://dev.mysql.com/doc/refman/8.4/en/optimizer-tracing-typical-usage.html)

## 审核操作记录

首次启动探针运行成功，但审核包裹脚本通过 Bash 标准输入传入，`docker compose exec -T` 读走后续脚本，导致该次只执行了启动、环境探针与清理。日志中的 `suite_exit=0` 来自包裹脚本提早结束。审核复跑时将无需输入的命令标准输入接至 `/dev/null`，并增加明确的完成标记。已采信的两轮产物来自纠正后重新启动的实例。归档日志仅去除了 Compose 进度行尾的渲染空格。[首次启动](auditor-01/initial-startup.txt) · [首次清理](auditor-01/initial-cleanup.txt) · [有效完成标记](auditor-01/cleanup.txt#L28)

## 提交前检查

- `git diff --exit-code 56b692d bed4de5 -- labs/mysql/03-selectivity/Makefile labs/mysql/03-selectivity/seed.sql labs/mysql/03-selectivity/sample.py labs/mysql/_env/compose.yaml` 与 `git diff --exit-code 3f5bd52 bed4de5 -- labs/mysql/03-selectivity/design.md` 均退出 0。
- `make -n -C labs/mysql/03-selectivity up seed run reset down` 退出 0，命令展开与实验说明一致。独立复跑七次 Make 调用退出 0，额外诊断及 `python3 -` 逐档校验均退出 0。[复跑清理](auditor-01/cleanup.txt) · [诊断](auditor-01/diagnostic-99900.txt) · [逐档校验](auditor-01/verification.txt)
- `python3 -m unittest discover -s scripts -p 'test_*.py'` 通过 10 项。`python3 scripts/lab.py`、`python3 scripts/lab.py --base bed4de5` 与 `git diff --cached --check` 均退出 0，MySQL 03 状态为 `AUDITED`。
