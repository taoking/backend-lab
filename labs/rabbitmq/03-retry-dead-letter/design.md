# 03 Quorum 重投与死信实验设计

## 实验问题

同样设置 `requeue=true`，RabbitMQ 4.3.4 的 Quorum 队列怎样区分主动归还和消费失败？按用户指定推进 03，采用[接手指南](../HANDOFF.md#03-预备方案)中的 PHP CLI 对照，观察两种响应怎样改变计数、源队列交付和死信去向。

## 固定环境与输入

- 复用[基础 Compose](../_env/compose.yaml)锁定的 RabbitMQ 4.3.4 镜像摘要、单节点 2 CPU、1 GiB、`lab-rabbitmq` 项目和回环端口 `13656`、`13672`。仅通过本题的 Compose 覆盖文件指定 vhost `dead-letter-retry` 与宿主机目录 `labs/rabbitmq/.lab-data/dead-letter-retry`。实验窗口独占本项目。记录 Broker、PHP、客户端的精确版本、镜像摘要、资源上限及容器 ID。
- 使用 PHP 8.4 CLI、锁定的 php-amqplib 3.7.5 和传递依赖，通过 AMQP 0-9-1 交互。
- 两组采用相同声明的空 durable Quorum 源队列，`delivery-limit=3`，禁用延迟重试。配置同样的 durable direct DLX、路由和死信目标队列。每组开始前均验证绑定、源队列与死信队列为空、无额外消费者，并记录 Broker 侧配置。同组只发布一条持久化消息，两组的消息 ID 和载荷一致。开启 Publisher Confirm，记录真实的 ACK、NACK 或退回。
- 每组在单个持续开放的消费者订阅上处理源队列交付，手动确认，`prefetch=1`。用独立通道观察死信交付。两组统一设定有限的源队列和死信观测窗口，每组至多发送 8 次重投响应。第 9 次交付如出现，记录后发送清理 ACK。该 ACK 单独归档，不计为重投或业务处理成功。

## 对照与事前预期

| 组别 | 唯一自变量 | 预期源队列交付 | 预期死信 |
| --- | --- | --- | --- |
| A | `basic.nack(multiple=false, requeue=true)` | 同一 ID 交付到第 9 次。获取计数随重投增长，失败投递计数保持初值 | 有限观测窗口内 0 条 |
| B | `basic.reject(requeue=true)` | 同一 ID 的获取计数与失败投递计数随重投增长，触发上限后停止交付 | 目标队列实际收到 1 条原始 ID，`x-death.reason=delivery_limit`，源队列名符合拓扑 |

在 RabbitMQ 4.3 中，投递上限以失败投递计数为依据。预期 B 在超过上限时进入死信，最后一次可见的源队列交付序号和头字段值由实测确定。只要拓扑、协议交互和观测窗口有效，A 在第 9 次前停止并产生 `delivery_limit` 死信、B 的失败计数保持初值，或 B 持续交付到第 9 次，均可推翻相应的预测。保留原始输出和异常诊断。[Quorum 投递计数与上限](https://www.rabbitmq.com/docs/4.3/quorum-queues#when-is-delivery-count-incremented) · [死信头字段](https://www.rabbitmq.com/docs/dlx#dead-lettered-effects-on-messages)

## 取证、复跑与局限

1. `up` 等待本题 vhost 可用。用 `seed` 准备拓扑和空队列，`run` 按组发布并确认后采样。每次源队列交付记录消息 ID、组内序号、`redelivered`、原始 `x-delivery-count` 和 `x-acquired-count`（含字段缺失），以及客户端实际发送的响应。保留两种计数头的原始表示。
2. 使用有限时间从死信队列读取实际消息。记录原始 ID、原始 `x-death` 中对应的原因和源队列名，统计匹配和额外交付。区分空轮询、正常观测窗口截止、协议异常和清理 ACK。断连、等待发布确认超时、拓扑不符或采样不完整时，应报告失败原因并保留结果。
3. 空实例首跑后，执行 `reset → seed → run`。同一容器内复位实验拓扑及消息，容器 ID 保持一致。用 `down` 核验项目容器、网络、临时卷、专用数据目录和监听端口清理。独立审核员再从空实例完整复跑首跑和复位。比较各轮交付计数及头字段序列、终止方式和死信证据，采样时间允许波动。
4. 结论限 RabbitMQ 4.3.4、单节点 Quorum 队列、AMQP 0-9-1、单订阅与 `prefetch=1`。版本差异依据官方资料说明。延迟退避、消费者故障、多节点切换、处理幂等和死信可靠性各需单独验证。
