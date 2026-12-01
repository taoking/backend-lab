# MySQL 03 验收书

2026-12-01（新加坡时间），统筹者 `coordinator` 签收。验收基于独立审核员 `mysql-03-auditor` 的提交 `d1e17a7`。历史设计、实施和静态审查事件保留。

decision PASS

| 门禁 | 核验结果 |
| --- | --- |
| 1 选题确认与假设 | 本次授权范围为 MySQL 03。冻结设计 `3f5bd52` 规定固定查询、投影和索引，在 100,000 行中改变命中比例。[预注册设计](../design.md) |
| 2 环境与版本 | 作者与审核员记录的固定镜像摘要一致，实测均为 MySQL 8.4.13 / aarch64、Docker 29.4.2、Compose v5.1.3。Compose 需支持 `up --wait --wait-timeout`。[共享编排](../../_env/compose.yaml) · [作者环境](executor-01/environment.txt) · [审核环境](auditor-01/environment.txt) |
| 3 清晰实现与命令 | 五个 Make 入口可按说明执行，Makefile、种子、采样程序和共享编排与受测实现 `56b692d` 一致。[命令](../README.md#预期与命令) · [运行入口](../Makefile) |
| 4 事前预期 | 设计预期 0.1% 档为非覆盖索引查找，99.9% 档为全表扫描。实测首尾均为索引查找，99.9% 档的预期落空已按设计诊断。[预期](../design.md#假设与证伪) · [端点诊断](auditor-01/diagnostic-99900.txt) |
| 5 真实原始证据 | 首跑和复位轮均保留 SQL、传统计划、执行树、统计、投影摘要及命令状态。审核首次启动的脚本输入问题及清理另有记录，完整采样来自纠正后重建的实例。[作者首轮](executor-01/fresh.txt) · [作者复位轮](executor-01/after-reset.txt) · [审核首轮](auditor-01/fresh.txt) · [审核复位轮](auditor-01/after-reset.txt) · [首次启动记录](auditor-01/initial-startup.txt) |
| 6 原理分析 | 四轮八档均使用 `idx_order_state` 的 `ref` 查找，投影的 `payload` 需要读取聚簇记录。99.9% 档估算 49,104 行、实际输出 99,900 行。最终选路的 `ref` 估算成本为 6,329.4，表扫描为 10,293.9。[逐档核对](auditor-01/verification.txt) · [优化器跟踪](auditor-01/diagnostic-99900.txt) |
| 7 变量控制 | 四轮共 32 档次均核对固定 SQL、DDL、统计流程、100,000 行输入、状态计数、256 字节 payload 和投影 SHA-256，按设计只改变匹配比例。[采样实现](../sample.py) · [逐档核对](auditor-01/verification.txt) |
| 8 局限与版本边界 | 结论适用于本题版本、行宽、分布和采样点。持久统计采样值和耗时有波动，表扫描候选只有成本估算，生产延迟和磁盘 I/O 需要另测。[工程边界](../design.md#工程边界) · [审核报告](audit-01.md) |
| 9 静态代码与原理审查 | `mysql-03-auditor` 与设计、实施、旧静态审查及统筹身份独立，已核查控制变量、运行入口和原理边界，签署通过。[审核报告](audit-01.md) |
| 10 干净环境独立复跑 | 审核主实例与作者实例的容器 ID 和 UUID 均不同。七次 Make 调用全部成功，复位后实验库计数为零，16 档次结果准确，端点跟踪也在新实例复现。统筹者复查项目容器、网络、卷均为空，13306 无监听。[审核环境](auditor-01/environment.txt) · [清理](auditor-01/cleanup.txt) · [诊断与清理](auditor-01/diagnostic-99900.txt) |
| 11 工程迁移与面试要点 | 分布改变且访问路径出乎预期时，可先用 `EXPLAIN ANALYZE` 对照估算和实际输出，再用 optimizer trace 核查候选路径及成本。[面试索引](../../interview.md) |

签收核验中，`git diff` 确认冻结设计和受测实现一致，`python3 scripts/lab.py --base bed4de5` 确认历史事件和证据保留，实验状态为 `AUDITED`。以下指纹绑定本题设计、实现、原始证据及共享环境。

sha256 9ea0f06dc6fc50079a1532b97cdf3be3977bacfd68647b8a121151eca51b37f1
