# Redis 03 验收书

2026-12-03（新加坡时间），统筹者 `redis-03-coordinator` 基于作者第四批和独立审核第五批签收。审核员 `redis-03-auditor` 的签署提交为 `4640121`。

decision PASS

| 门禁 | 核验结果 |
| --- | --- |
| 1 选题确认与假设 | 用户确认 Python、Fork 数据规模、COW 写入范围及持久化恢复三项对照。[预注册设计](../design.md) |
| 2 环境与版本 | 两方均使用固定摘要的 Redis 7.4.7 Alpine 及 Python 3.12.12 Alpine，记录了页大小、THP、挂载和 cgroup 口径。[作者环境](executor-04/environment.txt) · [审核环境](auditor-05/environment.txt) |
| 3 可运行实现与命令 | 统一五步入口用于两方空启动、首轮、复位轮和清理。复位保留恢复后的实例并验证清空逻辑库。[实验说明](../README.md) · [运行入口](../run.sh) |
| 4 事前预期 | 运行前登记了数据集大小对应的 Fork 假设、等速写入覆盖范围的 COW 假设和 RDB/AOF 恢复标记。[对照与预期](../design.md#对照与预期) |
| 5 原始证据 | 正式四轮共复核 48 次自然 Fork、16 个 COW 实验臂和 8 次重启恢复。早期超时、采样对齐异常、漏发与外部负载重叠仍可追溯。[作者首轮](executor-04/fresh.txt) · [作者复位](executor-04/after-reset.txt) · [审核首轮](auditor-05/fresh.txt) · [审核复位](auditor-05/after-reset.txt) · [重叠诊断](auditor-04/diagnosis.md) |
| 6 原理与证据 | 按轮次和持久化模式配对比较自然 Fork。COW 比较使用 Redis 估计峰值，容器匿名内存和文件缓存分开观察。恢复按标记与刷盘应答核对。[独立审核](audit-05.md) |
| 7 变量控制 | 自然 Fork 固定对象形态，按 16 与 128 MiB 对照。COW 固定 128 MiB、2 秒写窗和写入节奏，改变目标键覆盖范围并核对 99% 窗内门槛。[设计](../design.md) · [独立审核](audit-05.md) |
| 8 局限与版本边界 | COW 使用逐键测试延时以验证写窗重叠。延迟和内存绝对值适用本机容器环境，恢复为有序重启与 AOF 显式刷盘的条件。[原理与边界](../README.md#原理分析) |
| 9 独立静态审查 | 审核员与设计、实施和统筹身份分离，独立核查代码、配置、时序及持久化文件。[审核报告](audit-05.md) |
| 10 干净环境复跑与清理 | 审核使用与作者不同的 Redis 实例。正式窗口事件只记录 Redis。统筹复查项目容器、网络、卷与专用目录均已清除，两端口无监听。[作者清理](executor-04/cleanup.txt) · [审核事件](auditor-05/docker-events.txt) · [审核清理](auditor-05/cleanup.txt) |
| 11 工程与面试迁移 | 用 Fork 耗时排查主线程短暂停顿，用实际页改写和匿名内存估算 COW 余量，用恢复标记说明两种持久化边界。[面试索引](../../interview.md) |

sha256 2947dc03edef494b68dd4b7de88236cc5011c7a718a442ffa20f0ff40a062d89
