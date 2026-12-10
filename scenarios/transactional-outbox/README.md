# MySQL 与 RabbitMQ 事务 Outbox

订单提交和消息发布之间存在进程退出窗口。本场景验证订单与待发事件同事务持久化后的恢复路径，并复用 PHP 06 的消费去重思路处理 Relay 重复发布。

| 题号 | 工程问题 | 入口 |
| --- | --- | --- |
| 01 | 业务提交后如何恢复漏发？发布确认后再次退出会发送几次、入账几次？ | [实验](01-transactional-outbox/README.md) · [验收](01-transactional-outbox/results/acceptance.md) |

实施首跑、同实例复位与独立复跑均观察到基线零交付、Outbox 恢复一条交付、Relay 重试两条交付。重试组两条交付沿用同一事件 ID，最终只提交一笔流水。

Compose 项目为 `lab-scenario-transactional-outbox`，端口段 13800–13899，实验通过内部网络运行。依赖基线为 [PHP 06](../../labs/php/06-queue-idempotency/README.md)、[RabbitMQ 02](../../labs/rabbitmq/02-publisher-routing/README.md) 和 [RabbitMQ 07](../../labs/rabbitmq/07-consumer-ack-window/README.md)。
