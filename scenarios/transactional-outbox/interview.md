# 事务 Outbox 面试索引

| 问题 | 实测结论 | 证据 |
| --- | --- | --- |
| 写库后进程退出，怎样找回尚未发布的事件？ | 订单和待发事件同事务提交后，Relay 能用待发记录补发。实施和审核均观察到 A/B 组交付数 0/1。 | [独立复算](01-transactional-outbox/results/auditor-01/recompute.txt) |
| Relay 已收到发布确认却来不及标记时，如何限制业务副作用？ | 待发记录仍可重试。两条同事件 ID 的消息都确认消费，数据库唯一键拦住第二次业务写入，最终只有一笔已提交流水。 | [独立审核](01-transactional-outbox/results/audit-01.md) |
| 生产者回滚订单时，队列会收到事件吗？ | 同事务的订单与待发记录一起回滚，本次 Relay 查询结果为空，队列无待交付消息。 | [独立复跑](01-transactional-outbox/results/auditor-01/replay.txt) |
