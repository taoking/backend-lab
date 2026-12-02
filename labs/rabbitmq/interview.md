# RabbitMQ 面试索引

| 问题 | 证据入口 | 验证进度 |
| --- | --- | --- |
| Classic 与 Quorum 在 ACK 后是否会再把同一条消息交给新消费者？ | [01 独立复跑](01-queue-types/results/auditor-02/fresh.txt) | 已验收。A 手动 ACK 100 条，Broker 待交付和未确认数归零，B 在 5 秒窗口收到 0 条 |
| Stream 的消费者 ACK 与重读起点分别控制什么？ | [01 原理分析](01-queue-types/README.md#原理分析) · [复位证据](01-queue-types/results/auditor-02/after-reset.txt) | 已验收。ACK 补充订阅的交付信用，B 使用 `first` 读回保留窗口内相同的 100 个 ID |
| 怎样验证 Quorum 的积压实际已经清空？ | [01 统计诊断](01-queue-types/results/executor-01/diagnosis.md) · [四轮对照](01-queue-types/results/auditor-02/comparison.txt) | 已验收。四轮初始计数均尚未归零，需在限定时间内重复采样并核对新订阅的实际交付 |
