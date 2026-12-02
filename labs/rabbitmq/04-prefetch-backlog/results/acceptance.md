# RabbitMQ 04 验收书

2026-12-03（CST），统筹者 `rabbitmq-04-coordinator` 核验设计提交 `f661396`、实施提交 `0d95836`、独立审核提交 `f2a4817` 和四轮原始输出后签收。

decision PASS

| 门禁 | 核验结果 |
| --- | --- |
| 1 选题确认与假设 | 用户明确确认采用快/慢双消费者三档对照（`prefetch=0 / 1 / 10`）、PHP 8.4 CLI + `php-amqplib 3.7.5` 与 Quorum 队列。预注册设计明确固定变量、观测指标与可证伪判据。[设计](../design.md) |
| 2 环境与版本 | 实施与审核实例均复用固定镜像摘要的 RabbitMQ 4.3.4、2 CPU、1 GiB，隔离在专用 vhost `prefetch-backlog` 与 `.lab-data/prefetch-backlog`。客户端为 PHP 8.4.26 与 `php-amqplib 3.7.5`。[实施环境](executor-04/environment.txt) · [审核环境](auditor-01/environment.txt) |
| 3 清晰实现与命令 | 五步入口完整，代码简洁易读、常量显式易改，未硬编码 PHP 小补丁号阻断。[运行命令](../README.md#运行命令) · [PHP 实现](../experiment.php) · [入口脚本](../run.sh) |
| 4 事前预期 | 预注册设计提前写明组 A 出现大额未确认堆积与慢消费者拖尾，组 B `Unacked <= 2` 实现公平分发且排空最快，组 C `Unacked <= 20` 呈折中表现。[控制变量与事前预期](../design.md#控制变量与事前预期) |
| 5 真实原始证据 | 四轮共确认发布 `200×12=2,400` 条消息（0 NACK / 0 Return），快慢唯一 ID 集合均零重叠零缺失。组 A `Unacked` 峰值 `159–163`（单通道 `96`）、排空 `10.51–10.58 s`；组 B `Unacked <= 2`、快慢 `176–177 / 23–24`、排空 `2.43–2.54 s`；组 C `Unacked <= 20`、快慢 `170–171 / 29–30`、排空 `3.07–3.19 s`。前序三批调试现场完整保留。[四轮交叉比对](auditor-01/comparison.txt) · [实施首跑](executor-04/fresh.txt) · [采样诊断](executor-03/diagnosis.md) |
| 6 原理分析 | 结合 AMQP 0-9-1 `basic.qos` 信用窗口与 Quorum 队列默认 `collect_statistics_interval = 5000 ms` 机制，准确解释了 `prefetch=0` 轮询囤积、快消费者空等尾长与实时观测口径差异。[原理分析](../README.md#原理分析) |
| 7 变量控制 | 三组均先确认 `consumers == 2` 再突发发布 200 条 1 KiB 持久化消息，消除进程启动竞态；唯一自变量为每消费者 `prefetch_count`（`global=false`）。[独立审核](audit-01.md) · [审核首跑](auditor-01/fresh.txt) |
| 8 局限与版本边界 | 明确限定于 RabbitMQ 4.3.4 单节点 Quorum、本地低 RTT、固定 1 KiB 载荷与确定性耗时模拟；高 RTT 往返吞吐拐点与消费者崩溃大批量重投留待专项验证。[适用边界](../design.md#取证复跑与适用边界) |
| 9 独立静态审查 | 独立审核员 `rabbitmq-04-auditor` 核对设计零改动、控制变量、实时采样合理性与 README 数值对齐，确认无阻断项并签出 `decision PASS`。[独立审核](audit-01.md) |
| 10 干净环境独立复跑 | 实施容器 `94f0e28bf121` 与审核容器 `67bde594d376` 完全独立；各自复位轮容器 ID 不变。统筹复核 `lab-rabbitmq` 容器、网络、卷、临时数据目录及 `13656/13672` 端口均已彻底清理。[实施清理](executor-04/cleanup.txt) · [审核前置](auditor-01/preflight.txt) · [审核清理](auditor-01/cleanup.txt) |
| 11 工程迁移与面试要点 | 给出生产中禁用 `prefetch=0`、结合处理耗时与单条内存占用选定有界 `prefetch` 及排查 Quorum 队列瞬时积压的观测方法，并沉淀至方向面试索引。[面试要点](../README.md#面试要点) · [面试索引](../../interview.md) |

sha256 f4c4095e77cbbf19927d0619d6a408053ba8250e7cc36ffe02feb9059365840a
