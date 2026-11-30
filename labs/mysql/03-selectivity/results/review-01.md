# MySQL 03 独立技术审查

Technical Reviewer `mysql-03-reviewer-session`。交接基线 `80903b9`，设计 `3f5bd52`，受审实现 `56b692d`，作者证据 `b47fcef`。审查使用独立工作树，离线检查代码与原始日志。数据库复跑待独立验证。

decision PASS

## 证据与结论

| 核对项 | 判断与依据 |
| --- | --- |
| 假设与对照 | 设计先于实现与运行。八档固定 SQL、投影、总行数、表结构、主键装载顺序、会话设置与统计流程，仅按预定取模公式改变状态列分布。两轮每档都记录相同 DDL 与会话设置、一次 `ANALYZE TABLE` 和两类持久统计。物理页布局、统计估算和缓存可能随装载与采样变化。[设计](../design.md) · [采样实现](../sample.py) · [首轮](executor-01/fresh.txt) · [复位轮](executor-01/after-reset.txt) |
| 环境与清理 | 固定镜像摘要与首轮 `docker inspect` 记录一致。作者运行环境为 MySQL 8.4.13 / aarch64、Docker 29.4.2、Compose v5.1.3。容器限制为 1 CPU、1280 MiB，数据目录为 640 MiB tmpfs，缓冲池为 64 MiB。启动前项目资源为空，种子和复位前后 UUID 一致，复位探针返回剩余实验库 0。两次启动的清理记录均显示 `down` 退出 0，项目容器、网络、卷无输出，13306 无监听。[共享编排](../../_env/compose.yaml) · [作者环境](executor-01/environment.txt) · [复位](executor-01/after-reset.txt#L1) · [清理](executor-01/cleanup.txt) · [诊断清理](executor-01/diagnostic-99900.txt#L389) |
| 输入与投影 | 以 7919 对 100,000 的模逆元从命中余数逆推主键，再按数值主键排序，按设计生成每行 `id<TAB>payload<LF>` 并计算 SHA-256。两轮十六档次日志的 `sha256_actual` 和 `sha256_expected` 都与重算一致。日志同时显示每档全表 100,000 行、两种状态各为 `K` 和 `100000-K`、最短与最长 payload 均为 256 字节，原 SQL 与根节点输出均为 `K`。[主键生成](../seed.sql) · [首轮](executor-01/fresh.txt) · [复位轮](executor-01/after-reset.txt) |
| 路径与指标 | 两轮传统计划均为 `ref`、键 `idx_order_state`、`key_len=1`、`ref=const`，执行树均仅有 `Index lookup` 节点且 `loops=1`。查询包含二级索引外的 `payload`，需要取聚簇记录。两轮估算依次为 100、1,000、5,000、10,000、36,858、49,104、49,104、49,104。0.1% 符合预注册方向，99.9% 的全表扫描预期落空。八个采样点均未观察到切换，采样点之间的行为待测。[首轮](executor-01/fresh.txt) · [复位轮](executor-01/after-reset.txt) |
| 99.9% 异常诊断 | 作者另启不同 UUID 的实例，以同一实现记录相同 `ref` 和实际 99,900 行。诊断 JSON 的 `considered_access_paths` 显示 `ref` 估算 49,104 行，成本 6,329.4，标为选中。最终 `scan` 候选估算扫描 98,209 行、过滤后 49,104 行，成本 10,293.9。前置 `range_analysis` 另记表扫描成本 10,296 和 `range` 候选成本 17,186.7，后者因成本淘汰。跟踪的截断与权限标记均为 0。本批记录支持对候选选择的解释，49,104 的内部估算过程仍待证实。[诊断查询与执行树](executor-01/diagnostic-99900.txt#L150) · [跟踪候选](executor-01/diagnostic-99900.txt#L244) |
| 工程适用范围 | 在目标环境遇到订单分布变化，可比较实际计划和估算误差，再查所选路径及候选成本。若要调整索引，用目标版本、真实分布和实际负载另测延迟与写入成本。这里未实跑表扫描候选，执行树行数与成本无法给出表扫描实测延迟或磁盘 I/O 次数。[工程边界](../design.md#工程边界) · [诊断记录](executor-01/diagnostic-99900.txt) |

## 发现与复跑判据

- 无阻断项。版本说明有一处低风险缺口。`up` 依赖 Compose 支持 `--wait` 和 `--wait-timeout`，文档只写 v2 或更新。复跑优先沿用已测 v5.1.3，采用其他版本时先确认两参数可用。本轮受测实现可保持原样。[运行入口](../Makefile) · [环境要求](../README.md#环境和输入)
- 验证者使用独立工作树和同一受审实现。启动前记录 `lab-mysql` 无容器、网络和卷，13306 无监听。启动后留存本次镜像摘要、架构、MySQL 版本、统计及会话参数和空库探针；新 UUID 应区别于作者实跑和诊断 UUID。完成 `up → seed → run → reset → seed → run → down`，保留每步退出状态、复位后实验库为 0、两轮内 UUID 不变，以及归还时的项目与端口检查。[采样判据](../design.md#采样与交接判据) · [作者环境](executor-01/environment.txt) · [诊断实例](executor-01/diagnostic-99900.txt#L65)
- 逐档核对总行数、两种状态行数、payload 长度、实际结果行数、SHA-256 和根节点实际输出。逐档保留传统计划和完整执行树，检查键、访问节点、过滤节点与 `loops`。估算行数、统计采样值和耗时允许漂移。如两轮重现八档 `ref`，报告八个采样点无切换。99.9% 档若仍为 `ref`，按设计采集独立跟踪并分别核对最终 `ref`、`scan` 和前置 `range` 候选，成本无需精确复现。[首轮](executor-01/fresh.txt) · [复位轮](executor-01/after-reset.txt) · [诊断 SQL](executor-01/diagnostic-99900.txt#L167)
- 任一档出现路径差异时保留两份计划、执行树、相关统计与跟踪，单列波动档。只在各自跨轮稳定且相邻两档路径互异时报告区间。若诊断后仍无法复现作者的路径结论，或行数、摘要、节点输出与清理证据不符，记录差异和恢复条件后交回 Director。[冻结判据](../design.md#采样与交接判据)

## 本次执行的检查

- `git diff --check 3f5bd52 80903b9` 退出 0。`git diff --exit-code 56b692d 80903b9 -- labs/mysql/03-selectivity/Makefile labs/mysql/03-selectivity/seed.sql labs/mysql/03-selectivity/sample.py labs/mysql/_env` 与 `git diff --exit-code 3f5bd52 80903b9 -- labs/mysql/03-selectivity/design.md` 均退出 0。
- `make -n -C labs/mysql/03-selectivity up seed run reset down` 退出 0，展开五个入口。`python3 -c 'import ast, pathlib; ast.parse(pathlib.Path("labs/mysql/03-selectivity/sample.py").read_text())'` 退出 0。
- `python3 -` 离线解析作者两批日志及诊断 JSON，按上述模逆元算法重算并核对十六组行数与指纹，比较传统计划、执行树、会话设置、DDL、UUID、跟踪及清理输出，退出 0。
- `git diff --cached --check` 与 `python3 scripts/lab.py --base 80903b9` 均退出 0，MySQL 03 为 `REVIEWED`，MySQL 01 为 `ACCEPTED`。
