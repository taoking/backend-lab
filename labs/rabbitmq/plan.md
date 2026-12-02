# RabbitMQ 任务计划

## 任务与验收

首题对照 Classic、Quorum、Stream 在消费确认后的重读行为。客户端为 PHP CLI 和 php-amqplib。三组都要取得首轮消息 ID、ACK 和第二个订阅者的观测，并在复位后复跑。[预注册设计](01-queue-types/design.md)

## 实验事件

```lab-events
01-queue-types | PROPOSED | owner | rabbitmq-01-owner | README.md
01-queue-types | CONFIRMED | owner | rabbitmq-01-owner | 01-queue-types/design.md
```

## 待协调

实验分支为 `lab/rabbitmq-01-queue-types`。独立实施者完成首跑、同实例复位重跑和清理后移交独立审核员。后续选题见[研究路线](README.md)。
