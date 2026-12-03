# RabbitMQ 研究路线

[任务计划](plan.md) · [面试索引](interview.md) · [03 接手指南](HANDOFF.md) · [专题知识地图](../../governance/research.md)

| 研究问题 | 先修节点 | 机制与工程场景 | 一手资料 | 证据与优先级 |
| --- | --- | --- | --- | --- |
| [01 Classic、Quorum、Stream 在 ACK 后还能重读吗](01-queue-types/README.md) | AMQP 0-9-1 发布、订阅与 ACK | 比较工作队列的消费确认与 Stream 的保留、按偏移重读 | [确认](https://www.rabbitmq.com/docs/confirms) · [Streams](https://www.rabbitmq.com/docs/streams) | 已验收。四轮第二个订阅者均分别收到 0、0、100 条，Stream 从 `first` 读回相同 ID。[验收](01-queue-types/results/acceptance.md) |
| [02 发布端收到 Confirm 后，消息一定进队列了吗](02-publisher-routing/README.md) | 01、交换机绑定与路由键 | 对同一条无法路由的消息切换 `mandatory`，记录 Confirm、Return 和队列实际交付 | [发布确认时机](https://www.rabbitmq.com/docs/confirms#when-will-published-messages-be-confirmed-by-the-broker) | 已验收。四轮无法路由的消息均收到发布 ACK，开启 `mandatory` 时先收到 312 退回。[验收](02-publisher-routing/results/acceptance.md) |
| [03 失败消息怎样停止反复重投](03-retry-dead-letter/README.md) | 02、拒绝与重新入队 | 在 Quorum 上对照 `basic.nack` 和 `basic.reject`，核对交付次数与死信去向 | [Quorum 4.3 投递计数](https://www.rabbitmq.com/docs/4.3/quorum-queues#when-is-delivery-count-incremented) | 已验收。四轮中 `nack` 组到第 9 次交付由 ACK 收尾，`reject` 组第 4 次拒绝后实际收取 1 条死信。[验收](03-retry-dead-letter/results/acceptance.md) |
| [04 预取量怎样影响积压](04-prefetch-backlog/README.md) | 01、消费者处理速度 | 固定 200 条突发积压与快/慢双消费者（10 ms vs 100 ms），对照 `prefetch=0 / 1 / 10`，观测未确认峰值、任务倾斜与排空耗时 | [消费者预取](https://www.rabbitmq.com/docs/consumer-prefetch) | 已验收。四轮中 `prefetch=0` 均分 `100/100` 耗时 `10.51–10.58 s`，`prefetch=1` 压住 `Unacked <= 2` 耗时 `2.43–2.54 s`（加速 `4.14x–4.35x`），`prefetch=10` 耗时 `3.07–3.19 s`。[独立审核](04-prefetch-backlog/results/audit-01.md) · [验收](04-prefetch-backlog/results/acceptance.md) |
| [05 Quorum 三副本失去多数派前后怎样表现](05-quorum-failover/README.md) | 01、02、集群多数派 | 保持同一入口，停止初始 Leader，对照剩余两个与一个副本的发布确认、交付及恢复后的消息 ID | [Quorum Queues](https://www.rabbitmq.com/docs/4.3/quorum-queues#quorum-queue-behaviour) | 已验收。两个副本四轮均有发布 ACK 和交付，仅一个时发布 10 秒无确认且消费返回 541。恢复后读回全部种子和超时探针。[验收](05-quorum-failover/results/acceptance.md) |
| [06 死信路由恢复后能否补投](06-dlx-recovery/README.md) | 03、死信交换机和 Publisher Confirm | 暂时缺失目标绑定，对照 at-most-once 与 at-least-once，恢复绑定后按 ID 核查 | [Quorum 死信](https://www.rabbitmq.com/docs/4.3/quorum-queues#dead-lettering) | 已验收。10 秒恢复窗口旧 ID 四轮均为 0 对 1，两种策略的新正向对照均送达。[验收](06-dlx-recovery/results/acceptance.md) |
| [07 消费者在 ACK 前退出会怎样](07-consumer-ack-window/README.md) | 02、03、消费幂等 | 固定业务写入与手动 ACK，只改变进程退出时点，记录重投与业务写入次数 | [消费可靠性](https://www.rabbitmq.com/docs/4.3/reliability#data-safety-on-the-consumer-side) | 已验收。ACK 前终止四轮均同 ID 重投，SQLite 计数 2。Broker 处理 ACK 后终止四轮在 3 秒窗口均无交付，计数 1。[验收](07-consumer-ack-window/results/acceptance.md) |

## 共享环境

宿主机端口段为 13600–13699，Compose 项目名为 `lab-rabbitmq`。首题使用单节点，AMQP 和管理界面分别绑定 `127.0.0.1:13656` 和 `127.0.0.1:13672`。临时状态放在本方向的 `.lab-data/` 下，清理范围限本项目。
