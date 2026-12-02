# RabbitMQ 任务计划

## 任务与验收

首题对照 Classic、Quorum、Stream 在消费确认后的重读行为。客户端为 PHP CLI 和 php-amqplib。三组都要取得首轮消息 ID、ACK 和第二个订阅者的观测，并在复位后复跑。[预注册设计](01-queue-types/design.md)

## 实验事件

```lab-events
01-queue-types | PROPOSED | owner | rabbitmq-01-owner | README.md
01-queue-types | CONFIRMED | owner | rabbitmq-01-owner | 01-queue-types/design.md
01-queue-types | FAILED | executor | rabbitmq-01-executor | 01-queue-types/results/executor-01/fresh.txt,01-queue-types/results/executor-01/diagnostic.txt,01-queue-types/results/executor-01/cleanup.txt,01-queue-types/results/executor-01/diagnosis.md
01-queue-types | EXECUTED | executor | rabbitmq-01-executor | 01-queue-types/run.sh,01-queue-types/README.md,01-queue-types/results/executor-02/environment.txt,01-queue-types/results/executor-02/fresh.txt,01-queue-types/results/executor-02/after-reset.txt,01-queue-types/results/executor-02/cleanup.txt
01-queue-types | AUDITED | auditor | rabbitmq-01-auditor | 01-queue-types/results/audit-01.md,01-queue-types/results/auditor-02/preflight.txt,01-queue-types/results/auditor-02/up.txt,01-queue-types/results/auditor-02/environment.txt,01-queue-types/results/auditor-02/fresh.txt,01-queue-types/results/auditor-02/after-reset.txt,01-queue-types/results/auditor-02/comparison.txt,01-queue-types/results/auditor-02/cleanup.txt
```

## 待协调

实验分支为 `lab/rabbitmq-01-queue-types`。空实例首跑、同实例复位重跑与资源清理已完成，待独立审核。后续选题见[研究路线](README.md)。
