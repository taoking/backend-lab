# 事务 Outbox 面试索引

| 问题 | 对应设计 |
| --- | --- |
| 写库后进程退出，怎样找回尚未发布的事件？ | [01 发布前退出](01-transactional-outbox/design.md#对照和观测) |
| Relay 已收到发布确认却来不及标记时，如何限制业务副作用？ | [01 确认后重试](01-transactional-outbox/design.md#对照和观测) |
