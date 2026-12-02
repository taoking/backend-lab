# RabbitMQ 任务计划

## 任务与验收

首题已验收。使用 PHP CLI 和 php-amqplib，实施和独立审核共四轮。Classic、Quorum、Stream 的第一个订阅者均 ACK 100 条，第二个订阅者分别收到 0、0、100 条。[实验](01-queue-types/README.md) · [验收书](01-queue-types/results/acceptance.md)

## 实验事件

```lab-events
01-queue-types | PROPOSED | owner | rabbitmq-01-owner | README.md
01-queue-types | CONFIRMED | owner | rabbitmq-01-owner | 01-queue-types/design.md
01-queue-types | FAILED | executor | rabbitmq-01-executor | 01-queue-types/results/executor-01/fresh.txt,01-queue-types/results/executor-01/diagnostic.txt,01-queue-types/results/executor-01/cleanup.txt,01-queue-types/results/executor-01/diagnosis.md
01-queue-types | EXECUTED | executor | rabbitmq-01-executor | 01-queue-types/run.sh,01-queue-types/README.md,01-queue-types/results/executor-02/environment.txt,01-queue-types/results/executor-02/fresh.txt,01-queue-types/results/executor-02/after-reset.txt,01-queue-types/results/executor-02/cleanup.txt
01-queue-types | AUDITED | auditor | rabbitmq-01-auditor | 01-queue-types/results/audit-01.md,01-queue-types/results/auditor-02/preflight.txt,01-queue-types/results/auditor-02/up.txt,01-queue-types/results/auditor-02/environment.txt,01-queue-types/results/auditor-02/fresh.txt,01-queue-types/results/auditor-02/after-reset.txt,01-queue-types/results/auditor-02/comparison.txt,01-queue-types/results/auditor-02/cleanup.txt
01-queue-types | ACCEPTED | coordinator | rabbitmq-01-coordinator | 01-queue-types/results/acceptance.md
```

## 待协调

当前无资源占用。后续选题见[研究路线](README.md)。
