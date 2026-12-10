# 事务 Outbox 任务计划

用户已确认 PHP 06 → 事务 Outbox。PHP 06 已签收。场景 01 使用真实 MySQL、RabbitMQ 与 PHP CLI，观察订单、待发记录、发布确认、消费 ACK 和唯一键约束。[01 运行前设计](01-transactional-outbox/design.md)

## 实验事件

```lab-events
01-transactional-outbox | PROPOSED | owner | outbox-owner | README.md
01-transactional-outbox | CONFIRMED | owner | outbox-owner | 01-transactional-outbox/design.md
01-transactional-outbox | IMPLEMENTED | executor | outbox-01-executor | 01-transactional-outbox/run.sh,01-transactional-outbox/experiment.php
01-transactional-outbox | EXECUTED | executor | outbox-01-executor | 01-transactional-outbox/run.sh,01-transactional-outbox/README.md,01-transactional-outbox/results/executor-01/environment.txt,01-transactional-outbox/results/executor-01/build.txt,01-transactional-outbox/results/executor-01/fresh.txt,01-transactional-outbox/results/executor-01/after-reset.txt,01-transactional-outbox/results/executor-01/recompute.txt,01-transactional-outbox/results/executor-01/cleanup.txt
01-transactional-outbox | AUDITED | auditor | outbox-01-auditor | 01-transactional-outbox/results/audit-01.md,01-transactional-outbox/results/auditor-01/replay.txt,01-transactional-outbox/results/auditor-01/environment.txt,01-transactional-outbox/results/auditor-01/up.txt,01-transactional-outbox/results/auditor-01/server-final.txt,01-transactional-outbox/results/auditor-01/broker-stats.txt,01-transactional-outbox/results/auditor-01/recompute.txt,01-transactional-outbox/results/auditor-01/cleanup.txt,01-transactional-outbox/results/auditor-01/container-logs.txt
01-transactional-outbox | ACCEPTED | coordinator | outbox-01-coordinator | 01-transactional-outbox/results/acceptance.md
```

## 资源和交接

分支 `lab/scenario-01-transactional-outbox`，Compose 项目 `lab-scenario-transactional-outbox`。独立端口段 13800–13899，本题无宿主端口。实施首跑、同实例复位及独立复跑均通过。A/B/C 组的发布确认分别为 0、1、2，已提交流水分别为 0、1、1。容器、网络和卷均已释放。[验收](01-transactional-outbox/results/acceptance.md)
