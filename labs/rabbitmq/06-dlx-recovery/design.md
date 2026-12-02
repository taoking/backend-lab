# 06 死信路由恢复后的补投实验设计

## 实验问题与用户确认范围

源 Quorum 队列拒绝消息时，死信交换机存在但暂时缺失目标绑定。恢复绑定后，原消息会不会自动到达死信目标队列？用户已确认完成后续任务，沿用 RabbitMQ 4.3.4、PHP 8.4 CLI、php-amqplib 3.7.5 和 AMQP 0-9-1。

## 固定环境与输入

- 复用基础 Compose 锁定镜像摘要、2 CPU / 1 GiB 和项目名 `lab-rabbitmq`，用本题覆盖文件隔离 vhost、配置和 `.lab-data/dlx-recovery/`。宿主入口仅使用 `127.0.0.1:13656` 与需要的回环管理端口 `13672`。Broker 版本、容器 ID、实际策略和客户端版本随实跑保存。
- 每组独立使用一个 durable Quorum 源队列、一个 direct 死信交换机和一个 durable 目标队列。两组均使用固定路由键、`overflow=reject-publish`、已启用的 `stream_queue` feature flag、持久化消息和手动确认。策略只改变 `dead-letter-strategy`。通过本题独立的 `advanced.config` 将内部死信消费者的 `dead_letter_worker_publisher_confirm_timeout` 从 4.3.4 默认的 180000 ms 缩短至 3000 ms。两组用同一配置，保存 Broker 报告的生效值。
- 先确认源队列和目标队列为空，死信交换机存在且目标绑定缺失。向源队列发布 1 条带唯一 ID 的消息，记录 Publisher ACK 和 Return，实际读取该 ID 后发送单条 `basic.reject(requeue=false)`。绑定恢复前必须保存 Broker 侧已处理该拒绝的证据，优先使用隔离实验中按队列类型与策略标记的 rejected dead-letter counter 增量。至少一次组同时用同队列的无路由警告作为内部尝试证据。每组恢复绑定前实际轮询目标，核对 0 条。
- 两组在已验证故障触发后使用相同的观察窗口，恢复相同绑定，开启有界轮询。使用实际交付的 ID、载荷和 `x-death.reason=rejected`、源队列名、次数验证原消息。持续观测相同窗口并记录重复。恢复后的原 ID 观察窗口固定为 10 秒，覆盖多个重试周期。原 ID 观察窗口结束后，再发送明确区分的正向对照 ID，验证新增且被源队列拒绝的消息可以进入目标，两组同样执行。切勿由发布端重发原 ID。

## 控制变量与判据

| 组别 | dead-letter-strategy | 事前预期 |
| --- | --- | --- |
| A | `at-most-once` | 无路由期间完成拒绝，恢复绑定后的固定窗口内原 ID 仍为 0；新正向对照 ID 可送达。 |
| B | `at-least-once` | 无路由期间目标为空，恢复绑定后内部重试，目标至少收到一条原 ID 且 `x-death` 符合预期；新正向对照 ID 也可送达。 |

不能仅凭空轮询判定丢失。确认故障期间实际触发死信、恢复的绑定能送达且观察窗口够长后，才比较旧消息去向。任何有效反例保留原始输出。一次收到一份不能证明 exactly-once，若出现重复需原样记录。

## 复跑与适用边界

实现 `up / seed / run / reset / down`；复位保留同一 Broker 容器，只清理重建本题队列、绑定和策略，跨轮不可复用上一轮的 Broker 警告作证。实施和审核各空实例首跑及同实例复位重跑。要求故障窗口、策略、实际交付 ID 和头字段一致，重试延迟可漂移。结论限单节点上绑定缺失与恢复，永久路由错误、同时向多个目标和故障切换另行验证。[Quorum 死信策略](https://www.rabbitmq.com/docs/4.3/quorum-queues#dead-lettering) · [4.3.4 Broker 死信消费者](https://github.com/rabbitmq/rabbitmq-server/blob/v4.3.4/deps/rabbit/src/rabbit_fifo_dlx_worker.erl)
