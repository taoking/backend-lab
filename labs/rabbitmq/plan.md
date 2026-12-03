# RabbitMQ 任务计划

## 任务与验收

首题已验收。使用 PHP CLI 和 php-amqplib，实施和独立审核共四轮。Classic、Quorum、Stream 的第一个订阅者均 ACK 100 条，第二个订阅者分别收到 0、0、100 条。[实验](01-queue-types/README.md) · [验收书](01-queue-types/results/acceptance.md)

02 已验收。PHP 对照四轮均显示无法路由的消息也可收到发布 ACK，`mandatory=true` 时同一消息先收到 `312 NO_ROUTE`。匹配路由的正向校验每轮实际交付一条。[实验](02-publisher-routing/README.md) · [验收书](02-publisher-routing/results/acceptance.md)

03 已验收。在 RabbitMQ 4.3.4 Quorum 上，四轮中 `nack` 组均交付至第 9 次后由清理 ACK 收尾，死信 0 条。`reject` 组均在第 4 次拒绝后由死信队列收到 1 条原始消息，死信原因为 `delivery_limit`。[实验](03-retry-dead-letter/README.md) · [验收书](03-retry-dead-letter/results/acceptance.md)

04 已验收。在 RabbitMQ 4.3.4 Quorum 队列与快（10 ms）/慢（100 ms）双消费者 200 条突发积压下，四轮均显示 `prefetch=0` 按 `100/100` 轮询囤积（`Unacked` 峰 `159–163`，快消费者空等超 `9.2 s`，排空 `10.51–10.58 s`）；`prefetch=1` 将 `Unacked` 压在 `<= 2`，实现 `176–177 / 23–24` 公平分发（排空 `2.43–2.54 s`，提速 `4.14x–4.35x`）；`prefetch=10` 维持 `Unacked <= 20` 与 `170–171 / 29–30` 分配（排空 `3.07–3.19 s`）。[实验](04-prefetch-backlog/README.md) · [独立审核](04-prefetch-backlog/results/audit-01.md) · [验收书](04-prefetch-backlog/results/acceptance.md)

05 已验收。两个副本四轮均正向确认并交付。一个副本时握手成功，发布 10 秒无确认且消费收到 541。恢复后全部种子完成 ID 对账，四轮均读回超时探针。[实验](05-quorum-failover/README.md) · [验收书](05-quorum-failover/results/acceptance.md)

06 已验收。恢复绑定前，两种策略实际交付均为 0。恢复后 10 秒内 at-most-once 四轮均无旧 ID，at-least-once 四轮均补投 1 条，两组的新正向对照均送达。[实验](06-dlx-recovery/README.md) · [验收书](06-dlx-recovery/results/acceptance.md)

07 已验收。ACK 前终止四轮均收到相同消息 ID 且 redelivered=true，SQLite 累计写入 2 次。Broker 处理 ACK 后终止四轮均在 3 秒内无交付，写入 1 次。所有队列最终归零。[实验](07-consumer-ack-window/README.md) · [验收书](07-consumer-ack-window/results/acceptance.md)

## 实验事件

```lab-events
01-queue-types | PROPOSED | owner | rabbitmq-01-owner | README.md
01-queue-types | CONFIRMED | owner | rabbitmq-01-owner | 01-queue-types/design.md
01-queue-types | FAILED | executor | rabbitmq-01-executor | 01-queue-types/results/executor-01/fresh.txt,01-queue-types/results/executor-01/diagnostic.txt,01-queue-types/results/executor-01/cleanup.txt,01-queue-types/results/executor-01/diagnosis.md
01-queue-types | EXECUTED | executor | rabbitmq-01-executor | 01-queue-types/run.sh,01-queue-types/README.md,01-queue-types/results/executor-02/environment.txt,01-queue-types/results/executor-02/fresh.txt,01-queue-types/results/executor-02/after-reset.txt,01-queue-types/results/executor-02/cleanup.txt
01-queue-types | AUDITED | auditor | rabbitmq-01-auditor | 01-queue-types/results/audit-01.md,01-queue-types/results/auditor-02/preflight.txt,01-queue-types/results/auditor-02/up.txt,01-queue-types/results/auditor-02/environment.txt,01-queue-types/results/auditor-02/fresh.txt,01-queue-types/results/auditor-02/after-reset.txt,01-queue-types/results/auditor-02/comparison.txt,01-queue-types/results/auditor-02/cleanup.txt
01-queue-types | ACCEPTED | coordinator | rabbitmq-01-coordinator | 01-queue-types/results/acceptance.md
02-publisher-routing | PROPOSED | owner | rabbitmq-02-owner | README.md
02-publisher-routing | CONFIRMED | owner | rabbitmq-02-owner | 02-publisher-routing/design.md
02-publisher-routing | EXECUTED | executor | rabbitmq-02-executor | 02-publisher-routing/run.sh,02-publisher-routing/README.md,02-publisher-routing/results/executor-01/environment.txt,02-publisher-routing/results/executor-01/fresh.txt,02-publisher-routing/results/executor-01/after-reset.txt,02-publisher-routing/results/executor-01/cleanup.txt
02-publisher-routing | AUDITED | auditor | rabbitmq-02-auditor | 02-publisher-routing/results/audit-01.md,02-publisher-routing/results/auditor-01/preflight.txt,02-publisher-routing/results/auditor-01/environment.txt,02-publisher-routing/results/auditor-01/fresh.txt,02-publisher-routing/results/auditor-01/after-reset.txt,02-publisher-routing/results/auditor-01/comparison.txt,02-publisher-routing/results/auditor-01/cleanup.txt
02-publisher-routing | ACCEPTED | coordinator | rabbitmq-02-coordinator | 02-publisher-routing/results/acceptance.md
03-retry-dead-letter | PROPOSED | owner | rabbitmq-03-owner | HANDOFF.md
03-retry-dead-letter | CONFIRMED | owner | rabbitmq-03-owner | 03-retry-dead-letter/design.md
03-retry-dead-letter | FAILED | executor | rabbitmq-03-executor | 03-retry-dead-letter/results/executor-01/fresh.txt,03-retry-dead-letter/results/executor-01/diagnosis.md,03-retry-dead-letter/results/executor-01/cleanup.txt
03-retry-dead-letter | EXECUTED | executor | rabbitmq-03-executor | 03-retry-dead-letter/run.sh,03-retry-dead-letter/README.md,03-retry-dead-letter/results/executor-02/preflight.txt,03-retry-dead-letter/results/executor-02/environment.txt,03-retry-dead-letter/results/executor-02/fresh.txt,03-retry-dead-letter/results/executor-02/after-reset.txt,03-retry-dead-letter/results/executor-02/comparison.txt,03-retry-dead-letter/results/executor-02/cleanup.txt
03-retry-dead-letter | AUDITED | auditor | rabbitmq-03-auditor | 03-retry-dead-letter/results/audit-01.md,03-retry-dead-letter/results/auditor-01/preflight.txt,03-retry-dead-letter/results/auditor-01/up.txt,03-retry-dead-letter/results/auditor-01/environment.txt,03-retry-dead-letter/results/auditor-01/fresh.txt,03-retry-dead-letter/results/auditor-01/after-reset.txt,03-retry-dead-letter/results/auditor-01/comparison.txt,03-retry-dead-letter/results/auditor-01/cleanup.txt
03-retry-dead-letter | ACCEPTED | coordinator | rabbitmq-03-coordinator | 03-retry-dead-letter/results/acceptance.md
04-prefetch-backlog | PROPOSED | owner | rabbitmq-04-owner | README.md
04-prefetch-backlog | CONFIRMED | owner | rabbitmq-04-owner | 04-prefetch-backlog/design.md
04-prefetch-backlog | FAILED | executor | rabbitmq-04-executor | 04-prefetch-backlog/results/executor-01/environment.txt,04-prefetch-backlog/results/executor-01/fresh.txt,04-prefetch-backlog/results/executor-01/diagnosis.md,04-prefetch-backlog/results/executor-01/cleanup.txt,04-prefetch-backlog/results/executor-02/environment.txt,04-prefetch-backlog/results/executor-02/fresh.txt,04-prefetch-backlog/results/executor-02/diagnosis.md,04-prefetch-backlog/results/executor-02/cleanup.txt,04-prefetch-backlog/results/executor-03/environment.txt,04-prefetch-backlog/results/executor-03/fresh.txt,04-prefetch-backlog/results/executor-03/diagnosis.md,04-prefetch-backlog/results/executor-03/cleanup.txt
04-prefetch-backlog | EXECUTED | executor | rabbitmq-04-executor | 04-prefetch-backlog/run.sh,04-prefetch-backlog/README.md,04-prefetch-backlog/results/executor-04/environment.txt,04-prefetch-backlog/results/executor-04/fresh.txt,04-prefetch-backlog/results/executor-04/after-reset.txt,04-prefetch-backlog/results/executor-04/cleanup.txt
04-prefetch-backlog | AUDITED | auditor | rabbitmq-04-auditor | 04-prefetch-backlog/results/audit-01.md,04-prefetch-backlog/results/auditor-01/preflight.txt,04-prefetch-backlog/results/auditor-01/environment.txt,04-prefetch-backlog/results/auditor-01/fresh.txt,04-prefetch-backlog/results/auditor-01/after-reset.txt,04-prefetch-backlog/results/auditor-01/comparison.txt,04-prefetch-backlog/results/auditor-01/cleanup.txt
04-prefetch-backlog | ACCEPTED | coordinator | rabbitmq-04-coordinator | 04-prefetch-backlog/results/acceptance.md
05-quorum-failover | PROPOSED | owner | rabbitmq-05-owner | README.md
05-quorum-failover | CONFIRMED | owner | rabbitmq-05-owner | 05-quorum-failover/design.md
05-quorum-failover | FAILED | executor | rabbitmq-05-executor | 05-quorum-failover/results/executor-01/fresh.txt,05-quorum-failover/results/executor-01/diagnostic.txt,05-quorum-failover/results/executor-01/cleanup.txt,05-quorum-failover/results/executor-01/diagnosis.md,05-quorum-failover/results/executor-02/environment.txt,05-quorum-failover/results/executor-02/fresh.txt,05-quorum-failover/results/executor-02/cleanup.txt,05-quorum-failover/results/executor-02/diagnosis.md
05-quorum-failover | EXECUTED | executor | rabbitmq-05-executor | 05-quorum-failover/run.sh,05-quorum-failover/README.md,05-quorum-failover/results/executor-03/preflight.txt,05-quorum-failover/results/executor-03/environment.txt,05-quorum-failover/results/executor-03/fresh.txt,05-quorum-failover/results/executor-03/after-reset.txt,05-quorum-failover/results/executor-03/comparison.txt,05-quorum-failover/results/executor-03/cleanup.txt
05-quorum-failover | AUDITED | auditor | rabbitmq-05-auditor | 05-quorum-failover/results/audit-01.md,05-quorum-failover/results/auditor-01/preflight.txt,05-quorum-failover/results/auditor-01/up.txt,05-quorum-failover/results/auditor-01/environment.txt,05-quorum-failover/results/auditor-01/fresh.txt,05-quorum-failover/results/auditor-01/after-reset.txt,05-quorum-failover/results/auditor-01/comparison.txt,05-quorum-failover/results/auditor-01/cleanup.txt
05-quorum-failover | ACCEPTED | coordinator | rabbitmq-05-coordinator | 05-quorum-failover/results/acceptance.md
06-dlx-recovery | PROPOSED | owner | rabbitmq-06-owner | README.md
06-dlx-recovery | CONFIRMED | owner | rabbitmq-06-owner | 06-dlx-recovery/design.md
06-dlx-recovery | FAILED | executor | rabbitmq-06-executor | 06-dlx-recovery/results/executor-01/fresh.txt,06-dlx-recovery/results/executor-01/environment.txt,06-dlx-recovery/results/executor-01/cleanup.txt,06-dlx-recovery/results/executor-01/diagnosis.md
06-dlx-recovery | EXECUTED | executor | rabbitmq-06-executor | 06-dlx-recovery/run.sh,06-dlx-recovery/README.md,06-dlx-recovery/results/executor-02/preflight.txt,06-dlx-recovery/results/executor-02/environment.txt,06-dlx-recovery/results/executor-02/fresh.txt,06-dlx-recovery/results/executor-02/after-reset.txt,06-dlx-recovery/results/executor-02/comparison.txt,06-dlx-recovery/results/executor-02/cleanup.txt
06-dlx-recovery | AUDITED | auditor | rabbitmq-06-auditor | 06-dlx-recovery/results/audit-01.md,06-dlx-recovery/results/auditor-01/preflight.txt,06-dlx-recovery/results/auditor-01/up.txt,06-dlx-recovery/results/auditor-01/environment.txt,06-dlx-recovery/results/auditor-01/fresh.txt,06-dlx-recovery/results/auditor-01/after-reset.txt,06-dlx-recovery/results/auditor-01/comparison.txt,06-dlx-recovery/results/auditor-01/cleanup.txt,06-dlx-recovery/results/auditor-01/checks.txt
06-dlx-recovery | ACCEPTED | coordinator | rabbitmq-06-coordinator | 06-dlx-recovery/results/acceptance.md
07-consumer-ack-window | PROPOSED | owner | rabbitmq-07-owner | README.md
07-consumer-ack-window | CONFIRMED | owner | rabbitmq-07-owner | 07-consumer-ack-window/design.md
07-consumer-ack-window | FAILED | executor | rabbitmq-07-executor | 07-consumer-ack-window/results/executor-01/fresh.txt,07-consumer-ack-window/results/executor-01/after-reset.txt,07-consumer-ack-window/results/executor-01/cleanup.txt,07-consumer-ack-window/results/executor-01/stdio-diagnostic.txt,07-consumer-ack-window/results/executor-01/diagnosis.md
07-consumer-ack-window | EXECUTED | executor | rabbitmq-07-executor | 07-consumer-ack-window/run.sh,07-consumer-ack-window/README.md,07-consumer-ack-window/results/executor-02/preflight.txt,07-consumer-ack-window/results/executor-02/environment.txt,07-consumer-ack-window/results/executor-02/fresh.txt,07-consumer-ack-window/results/executor-02/after-reset.txt,07-consumer-ack-window/results/executor-02/comparison.txt,07-consumer-ack-window/results/executor-02/cleanup.txt
07-consumer-ack-window | AUDITED | auditor | rabbitmq-07-auditor | 07-consumer-ack-window/results/audit-01.md,07-consumer-ack-window/results/auditor-01/preflight.txt,07-consumer-ack-window/results/auditor-01/up.txt,07-consumer-ack-window/results/auditor-01/environment.txt,07-consumer-ack-window/results/auditor-01/fresh.txt,07-consumer-ack-window/results/auditor-01/after-reset.txt,07-consumer-ack-window/results/auditor-01/comparison.txt,07-consumer-ack-window/results/auditor-01/cleanup.txt,07-consumer-ack-window/results/auditor-01/checks.txt
07-consumer-ack-window | ACCEPTED | coordinator | rabbitmq-07-coordinator | 07-consumer-ack-window/results/acceptance.md
```

## 待协调

本轮确认的 05、06、07 均已签收，RabbitMQ 01–07 均已验收。方向工作树、Compose 项目与预留端口均已归还。
