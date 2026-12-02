# RabbitMQ 03 接手指南

## 当前状态

- [01 队列类型实验](01-queue-types/README.md) 和 [02 发布确认与路由退回实验](02-publisher-routing/README.md) 均已验收。02 的 [验收书](02-publisher-routing/results/acceptance.md) 链接实施与独立复跑证据。
- 03 已验收。下文保留立项前交接范围与开工顺序，实验命令见 [03 实验说明](03-retry-dead-letter/README.md)，四轮实测和清理证据见 [03 验收书](03-retry-dead-letter/results/acceptance.md)。
- 仓库入口为 `/Users/tao/workspace/backend-lab`。方向工作树为 `/Users/tao/workspace/backend-lab-rabbitmq`。在本机从已含 02 验收的本地 `main` 开始。

## 03 预备方案

**问题**　RabbitMQ 4.3.4 中，为什么同样使用 `requeue=true`，有的失败消息会触发投递上限，有的还在反复交付？

- 沿用 RabbitMQ 4.3.4 单节点、PHP 8.4 CLI、php-amqplib 3.7.5、AMQP 0-9-1 和 [基础 Compose](_env/compose.yaml) 的镜像摘要、2 CPU、1 GiB。沿用项目名 `lab-rabbitmq` 和回环端口 13656、13672。仿照 [02 的隔离方式](02-publisher-routing/design.md#固定环境与输入)，在 03 目录添加覆盖文件，使用 vhost `dead-letter-retry` 及 `labs/rabbitmq/.lab-data/dead-letter-retry`。01 和 02 的验收指纹都覆盖基础 Compose。
- 两组的源队列均为 durable Quorum，`delivery-limit=3`，绑定可用的同一配置的 DLX 和死信目标队列。每组灌入同一条带 ID 的持久化消息，记录发布确认。两组以各自空的队列和死信观察开始，单消费者、手动确认、每消费者 `prefetch=1`。关闭延迟重试，固定两组的队列配置、消息体和发布方式。
- A 每次使用单条 `basic.nack(requeue=true)`，B 每次使用 `basic.reject(requeue=true)`。每次交付记录消息 ID、序号、`redelivered`、原始 `x-delivery-count` 和 `x-acquired-count`（含缺失），并记录实际发送的响应。使用同一开放订阅完成一组，以免断连或通道关闭将未确认消息计为一次失败。
- 给两组相同的时间上限与最多 8 次重投操作。若收到第 9 次交付，记录证据后 ACK 退出。随后在有限窗口内独立观测死信队列，以原始消息 ID、`x-death` 原因、源队列名和实际条数作为证据。前置确认拓扑中存在 DLX、绑定和目标队列，空轮询、协议超时与清理 ACK 分开记。
- **预期**　A 的获取计数增长而失败投递计数不增长，同 ID 可超过配置上限继续交付，死信为 0。B 的失败投递计数随 reject 增长，达到 Broker 的上限语义后停止重投，目标队列得到 1 条原始 ID，`x-death.reason=delivery_limit`。以实测确定最后一次交付序号。留存有效反例和版本边界。 [Quorum 投递计数](https://www.rabbitmq.com/docs/4.3/quorum-queues#when-is-delivery-count-incremented) · [死信头字段](https://www.rabbitmq.com/docs/dlx#dead-lettered-effects-on-messages)

## 开工交接记录

1. 在根仓库依次读 [AGENTS.md](../../AGENTS.md)、[README.md](../../README.md)、[根计划](../../plan.md)，再读 [RabbitMQ 路线](README.md)、[方向计划](plan.md) 和本页。用 `python3 scripts/lab.py` 核对 02 为 `ACCEPTED`。查 `git worktree list`、方向工作树状态、项目容器/网络/卷和 13656、13672 的监听；确认该方向和项目已交还。
2. 工作树干净且 03 分支未建时，在现有方向工作树执行 `git -C /Users/tao/workspace/backend-lab-rabbitmq switch -c lab/rabbitmq-03-retry-dead-letter main`。已有 03 分支时先按方向计划确认阶段和写者，再续用该分支。
3. 统筹者按 [立项规程](../../.agents/skills/lab-topic-owner/SKILL.md) 将上面的范围落到 `labs/rabbitmq/03-retry-dead-letter/design.md`，追加 `PROPOSED → CONFIRMED`。依照 [统筹规程](../../.agents/skills/lab-coordinator/SKILL.md) 串行派发唯一实施者和全新独立审核员。使用本题五步入口，归档空实例首跑、同实例复位、独立首跑和独立复位的原始日志，清理后签收。02 的 [五步入口](02-publisher-routing/README.md#运行命令) 可作参考。
4. 采集脚本从文件执行或通过 `bash -c` 运行，辅助 Docker 命令与正文脚本输入隔离。证据以实际协议回调和交付为准。Broker 统计必要时有限轮询，失败批次保留，复跑另起批次。
