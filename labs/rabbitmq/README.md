# RabbitMQ 研究路线

[任务计划](plan.md) · [面试索引](interview.md) · [专题知识地图](../../governance/research.md)

| 研究问题 | 先修节点 | 机制与工程场景 | 一手资料 | 证据与优先级 |
| --- | --- | --- | --- | --- |
| [01 Classic、Quorum、Stream 在 ACK 后还能重读吗](01-queue-types/README.md) | AMQP 0-9-1 发布、订阅与 ACK | 比较工作队列的消费确认与 Stream 的保留、按偏移重读 | [确认](https://www.rabbitmq.com/docs/confirms) · [Streams](https://www.rabbitmq.com/docs/streams) | 已验收。四轮第二个订阅者均分别收到 0、0、100 条，Stream 从 `first` 读回相同 ID。[验收](01-queue-types/results/acceptance.md) |
| 02 怎样定位投递链路丢消息 | 01、绑定与路由 | 对照 Publisher Confirm、Mandatory Return 与消费者 ACK，观察发布结果、返回和重投 | [确认](https://www.rabbitmq.com/docs/confirms) | 后续候选 |
| 03 失败消息怎样停止反复重投 | 02、拒绝与重新入队 | 对照重投与有界重试，核对交付次数与死信去向 | [Quorum 毒丸消息处理](https://www.rabbitmq.com/docs/quorum-queues#poison-message-handling) | 后续候选 |
| 04 预取量怎样影响积压 | 01、消费者处理速度 | 固定负载和处理耗时，对照预取量，观测未确认数、积压与排空时间 | [消费者预取](https://www.rabbitmq.com/docs/consumer-prefetch) | 后续候选 |
| 05 Quorum 队列在节点故障时何时还能服务 | 01、集群成员和多数派 | 三节点下控制存活成员数量，观测可用性和已确认消息 ID | [Quorum Queues](https://www.rabbitmq.com/docs/quorum-queues) | 后续候选 |

## 共享环境

宿主机端口段为 13600–13699，Compose 项目名为 `lab-rabbitmq`。首题使用单节点，AMQP 和管理界面分别绑定 `127.0.0.1:13656` 和 `127.0.0.1:13672`。临时状态放在本方向的 `.lab-data/` 下，清理范围限本项目。
