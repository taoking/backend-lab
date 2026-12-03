# RabbitMQ 面试索引

| 问题 | 证据入口 | 验证进度 |
| --- | --- | --- |
| Classic 与 Quorum 在 ACK 后是否会再把同一条消息交给新消费者？ | [01 独立复跑](01-queue-types/results/auditor-02/fresh.txt) | 已验收。A 手动 ACK 100 条，Broker 待交付和未确认数归零，B 在 5 秒窗口收到 0 条 |
| Stream 的消费者 ACK 与重读起点分别控制什么？ | [01 原理分析](01-queue-types/README.md#原理分析) · [复位证据](01-queue-types/results/auditor-02/after-reset.txt) | 已验收。ACK 补充订阅的交付信用，B 使用 `first` 读回保留窗口内相同的 100 个 ID |
| 怎样验证 Quorum 的积压实际已经清空？ | [01 统计诊断](01-queue-types/results/executor-01/diagnosis.md) · [四轮对照](01-queue-types/results/auditor-02/comparison.txt) | 已验收。四轮初始计数均尚未归零，需在限定时间内重复采样并核对新订阅的实际交付 |
| 发布者收到 Confirm ACK，怎样确认是否路由到队列？ | [02 独立复跑](02-publisher-routing/results/auditor-01/fresh.txt) | 已验收。无匹配绑定时两组都收到发布 ACK，开启 `mandatory` 的一组先收到 `312 NO_ROUTE`，两组实际取消息均为空 |
| 如何区分发布确认、路由退回和消费确认？ | [02 原理分析](02-publisher-routing/README.md#原理分析) · [四轮比对](02-publisher-routing/results/auditor-01/comparison.txt) | 已验收。记录 Publish ACK、Return 和队列交付，匹配路由的消息交付后再由消费者 ACK |
| 为什么两种消费响应都使用 `requeue=true`，却只有一组触发 Quorum 的投递上限？ | [03 原理与应用](03-retry-dead-letter/README.md#原理与应用) · [独立首跑](03-retry-dead-letter/results/auditor-01/fresh.txt) | 已验收。4.3.4 Quorum 用失败投递计数判定上限，`nack` 只增加获取计数，`reject` 同时增加两项 |
| 怎样证实触发投递上限后，原消息已进入死信队列？ | [03 独立复位](03-retry-dead-letter/results/auditor-01/after-reset.txt) · [四轮比对](03-retry-dead-letter/results/auditor-01/comparison.txt) | 已验收。读出同 ID、同载荷的消息，核对 `x-death` 中的原因 `delivery_limit`、源队列名与死信次数 |
| 为什么消费端不设 `prefetch`（`prefetch=0`）会导致“快机器闲死、慢机器累死”且排空极慢？ | [04 原理分析](04-prefetch-backlog/README.md#原理分析) · [四轮比对](04-prefetch-backlog/results/auditor-01/comparison.txt) | 已验收。`prefetch=0` 按 `100/100` 轮询预推，`Unacked` 峰 `159–163`，快消费者空等超 `9.2 s`；`prefetch=1` 压住 `Unacked <= 2` 实现 `176–177 / 23–24` 公平分发，总排空提速 `4.14x–4.35x` |
| 生产里既然 `prefetch=1` 排空最快，为何还要对照 `prefetch=10` 这类有界窗口？ | [04 面试要点](04-prefetch-backlog/README.md#面试要点) · [独立审核](04-prefetch-backlog/results/audit-01.md) | 已验收。本地低 RTT 下 `prefetch=10` 在途 `<= 20` 仅比 `prefetch=1` 慢约 `0.6 s`（末尾慢消费者最多多囤 10 条），而在跨机房较高网络 RTT 下适度有界预取可掩盖 ACK 往返空窗，兼顾吞吐与隔离 |
| 三副本 Quorum 只剩一个节点，握手成功时怎样核对队列可用？ | [05 四轮对账](05-quorum-failover/results/auditor-01/comparison.txt) · [验收](05-quorum-failover/results/acceptance.md) | 已验收。两个副本可正向确认和交付。一个副本时握手成功，10 秒内无正向确认，消费返回 541。恢复后四轮读回未获确认的同 ID 探针。 |
| 死信目标暂时没有绑定，恢复后旧消息能否补投？ | [06 四轮对账](06-dlx-recovery/results/auditor-01/comparison.txt) · [验收](06-dlx-recovery/results/acceptance.md) | 已验收。固定缺失绑定，在 10 秒恢复窗口内 at-most-once 四轮旧 ID 为 0，at-least-once 均为 1。两组新正向对照均送达。 |
| 业务事务提交后，消费者在 ACK 前退出为什么会执行两次同一更新？ | [07 四轮对账](07-consumer-ack-window/results/auditor-01/comparison.txt) · [验收](07-consumer-ack-window/results/acceptance.md) | 已验收。ACK 前终止四轮同 ID 重投，SQLite 计数 2。Broker 处理 ACK 后终止四轮 3 秒内均无交付，计数 1。 |
