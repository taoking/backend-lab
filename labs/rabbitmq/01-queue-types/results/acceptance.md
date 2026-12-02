# RabbitMQ 01 验收书

2026-12-02，统筹者 `rabbitmq-01-coordinator` 签收实施提交 `607de57` 和独立审核提交 `d98401b`。实施与审核各取得一次空实例首跑和一次同实例复位重跑。

decision PASS

| 门禁 | 核验结果 |
| --- | --- |
| 1 选题确认与假设 | 用户认可三种队列的 ACK 后重读对照，并选择 PHP 客户端。设计在实跑前登记。[设计](../design.md) |
| 2 环境与版本 | 双方使用 RabbitMQ 4.3.4、PHP 8.4.26、php-amqplib 3.7.5、同一镜像摘要和资源上限。[实施环境](executor-02/environment.txt) · [独立环境](auditor-02/environment.txt) |
| 3 清晰实现与命令 | PHP 测试脚本直接发送 AMQP 发布、订阅和 ACK，五步入口均经实跑。[代码](../experiment.php) · [运行命令](../README.md#运行命令) |
| 4 事前预期 | 三组 A 均取得并确认 100 个 ID。B 的预期计数依次为 0、0、100，Stream 重读相同 ID。[预注册判据](../design.md#观测与判据) |
| 5 真实原始证据 | 统筹复算四轮 JSON 输出，1,200 条发布确认完整，无 NACK 或 Return。三组 A 均确认 100 条，B 均为 0、0、100。初次实施的计数故障和中止的初次审核采集都有保留。[实施首跑](executor-02/fresh.txt) · [实施复位](executor-02/after-reset.txt) · [独立复核](auditor-02/comparison.txt) · [诊断](executor-01/diagnosis.md) |
| 6 原理分析 | Classic、Quorum 的已确认投递移出待处理状态。Stream 的 ACK 补充订阅信用，保留窗口内的消息可按偏移再读。四轮 Quorum 的待交付计数均前三笔为 100、第四笔归零，B 随后才建立订阅。[原理](../README.md#原理分析) · [独立审核](audit-01.md) |
| 7 变量控制 | 三组同节点、同协议、同负载、同样的 Confirm、逐条 ACK 与每消费者预取 20。Stream 两次订阅使用同一 `first` 偏移。A 和 B 使用分别建立的连接，无追加发布。[代码](../experiment.php) · [独立首跑](auditor-02/fresh.txt) |
| 8 局限与版本边界 | 结论覆盖单节点 RabbitMQ 4.3.4 的消费语义与 5 秒观测窗。多节点副本故障、持久化介质回收和吞吐属于独立课题。[设计范围](../design.md#适用范围) |
| 9 静态独立审核 | `rabbitmq-01-auditor` 独立核对锁定版本、控制变量、ACK 和订阅顺序、采样上限与原理表述。[审核报告](audit-01.md) |
| 10 干净环境独立复跑 | 审核容器 `b88fafe53869f` 与实施容器 `4a28cb979e7a` 不同，审核复位前后 ID 一致。统筹复查 Compose 项目无容器、网络、卷和绑定数据目录，两个端口无监听。[实施清理](executor-02/cleanup.txt) · [审核复位](auditor-02/after-reset.txt) · [审核清理](auditor-02/cleanup.txt) |
| 11 工程迁移与面试要点 | 工作队列的处理完成与历史回放有不同语义。需要回放时须结合 Stream 的保留窗口和订阅起点。Broker 计数用于辅助核对，并与实际交付相互印证。[面试索引](../../interview.md) |

sha256 8a84879fecd8174d1ce16d9a45ab9568441f45064d5cef8cb7639cc40faa0157
