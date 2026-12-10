# 事务 Outbox 任务计划

用户已确认 PHP 06 → 事务 Outbox。PHP 06 已签收。场景 01 使用真实 MySQL、RabbitMQ 与 PHP CLI，观察订单、待发记录、发布确认、消费 ACK 和唯一键约束。[01 运行前设计](01-transactional-outbox/design.md)

## 实验事件

```lab-events
01-transactional-outbox | PROPOSED | owner | outbox-owner | README.md
01-transactional-outbox | CONFIRMED | owner | outbox-owner | 01-transactional-outbox/design.md
```

## 资源和交接

分支 `lab/scenario-01-transactional-outbox`，Compose 项目 `lab-scenario-transactional-outbox`。独立端口段 13800–13899，本题无宿主端口。实施移交后由新审核会话复跑，统筹验收后释放项目资源。
