# RabbitMQ · 03 Quorum 重投与死信

Quorum 队列收到两种带有 `requeue=true` 的消费响应时，何时继续重投，何时将消息转入死信队列？本实验把响应方法作为唯一自变量。[预注册设计](design.md)

## 环境与代码

- RabbitMQ 4.3.4 单节点，2 CPU、1 GiB，Compose 项目 `lab-rabbitmq`。使用[锁定镜像](../_env/compose.yaml)及[本题覆盖文件](compose.override.yaml)，AMQP 与管理端口分别为 `127.0.0.1:13656` 和 `127.0.0.1:13672`。本题使用 vhost `dead-letter-retry`，Broker 数据位于方向目录的 `.lab-data/dead-letter-retry`。
- PHP 8.4 CLI、Composer、php-amqplib 3.7.5，使用 AMQP 0-9-1。[依赖锁](composer.lock) · [运行环境](results/executor-02/environment.txt)
- [PHP 测试代码](experiment.php)由运行入口逐组调用。每组向同一个 durable Quorum 队列 `lab03.source` 发布一条相同 ID 和载荷的持久化消息。源队列的投递上限设为 3，延迟重试关闭，经 direct 交换机 `lab03.dead` 路由到 durable Classic 队列 `lab03.dlq`。每组开始前检查实际队列参数、绑定及空队列，等待该消息的发布 ACK。
- 两组都通过一个持续开放的订阅收取源队列消息，手动确认，`prefetch=1`。源队列观测上限为 3 秒，每组最多发出 8 次重投响应。若收到第 9 次交付，记录后发清理 ACK。先用独立通道轮询死信队列 2 秒，再取消源订阅。

## 运行命令

从仓库根目录进入本题目录。执行期间独占本方向 Compose 项目和回环端口。`up` 通过 PHP 登录本题 vhost 并完成 AMQP 通道握手来确认就绪。

```sh
cd labs/rabbitmq/03-retry-dead-letter
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

`seed` 声明空拓扑，`run` 逐组发布确定性输入。`reset` 删除本题两队列和交换机，保留 Broker 容器。`down` 移除项目容器、网络、卷和本题数据目录。

## 事前预期

| 组别 | 每次消费响应 | 源队列预期 | 死信队列预期 |
| --- | --- | --- | --- |
| A | `basic.nack(multiple=false, requeue=true)` | 获取计数增长，失败投递计数保持初值，持续交付至第 9 次 | 观测窗口内 0 条 |
| B | `basic.reject(requeue=true)` | 两类计数随重投增加，超过投递上限时停止交付 | 1 条原始消息，死信原因为 `delivery_limit` |

## 真实运行结果

2026-12-03，RabbitMQ 4.3.4、PHP 8.4.26、php-amqplib 3.7.5。在空实例首跑与同容器复位重跑中，每组均收到 `poison-001` 的发布 ACK，以下结果一致。[首跑原始输出](results/executor-02/fresh.txt) · [复位重跑原始输出](results/executor-02/after-reset.txt) · [两轮对照](results/executor-02/comparison.txt)

| 组别 | 源交付数 | `x-acquired-count` | `x-delivery-count` | 死信队列实际收到 |
| --- | ---: | --- | --- | --- |
| A | 9 | 首次缺失，重投为 1 至 8 | 9 次均缺失 | 0 条 |
| B | 4 | 首次缺失，重投为 1 至 3 | 首次缺失，重投为 1 至 3 | 1 条 `poison-001`，`x-death.reason=delivery_limit`，`x-death.queue=lab03.source` |

两组的首次交付 `redelivered=false`，后续交付均为 `true`。A 发出 8 次 `nack`，第 9 次交付由清理 ACK 结束。B 发出 4 次 `reject`，第 4 次交付携带失败计数 3。发出第 4 次 `reject` 后，在源队列观测窗口内未收到第 5 次交付，死信队列实际交付相同 ID 和载荷共 1 条，`x-death.count=1`。[首跑交付与死信](results/executor-02/fresh.txt) · [复跑交付与死信](results/executor-02/after-reset.txt)

第一批因证据校验器误读 Broker 队列参数结构，在发布前停止。修正后从空环境重跑。成功批次下线后，容器、网络、卷、两个端口监听和本题数据目录均已清除。[失败批诊断](results/executor-01/diagnosis.md) · [成功批清理](results/executor-02/cleanup.txt)

## 原理与应用

RabbitMQ 4.3 的 Quorum 队列分别记录获取和失败投递。`basic.nack` 的显式归还计入获取，`basic.reject` 的消费失败同时计入两类计数。Broker 使用失败投递计数判断投递上限。4.3.4 的实现在归还时先增加相关计数，再检查 `DeliveryCount > DeliveryLimit`。因而本题的失败计数为 3 时仍可见第 4 次交付，经过第 4 次 `reject` 后触发死信。[4.3 投递计数表](https://www.rabbitmq.com/docs/4.3/quorum-queues#when-is-delivery-count-incremented) · [4.3.4 队列归还实现](https://github.com/rabbitmq/rabbitmq-server/blob/v4.3.4/deps/rabbit/src/rabbit_fifo.erl#L2249-L2256) · [实际计数](results/executor-02/fresh.txt)

从 4.2 或更早版本升级到 4.3 时，依赖 `nack(requeue=true)` 累计失败次数的消费者应复核重试行为。若应用语义是消费失败并允许再次尝试，可以评估 `reject(requeue=true)` 搭配投递上限，同时核对 DLX、路由和目标队列，并对实际死信交付设置观测。本实验的单节点对照覆盖两种显式响应。延迟退避、消费者故障、多节点和死信发布可靠性需要相应的独立实验。[升级行为](https://www.rabbitmq.com/docs/4.3/quorum-queues#poison-message-handling) · [死信路由](https://www.rabbitmq.com/docs/dlx#routing-dead-lettered-messages)

## 面试要点

- **为什么打开 `requeue` 还会进死信？** 在 4.3.4 Quorum 队列中，`reject` 的失败归还是一次失败计数，超出投递上限便可转入已配置的 DLX。本题第 4 次 `reject` 后目标队列收到了同一条消息。[原始输出](results/executor-02/fresh.txt)
- **怎样区分被多次获取和多次失败？** 查看 `x-acquired-count` 与 `x-delivery-count`。A 的重投带着增长的获取计数，失败计数头始终缺失。B 自第 2 次交付起两个计数均增长。[交付序列](results/executor-02/after-reset.txt)
- **`x-death.count=1` 怎么解释？** 它表示同一队列和同一原因组合的一次死信事件。重投历史从源队列交付序列和两个计数头读取。[死信头字段](https://www.rabbitmq.com/docs/dlx#dead-lettered-effects-on-messages) · [原始输出](results/executor-02/fresh.txt)

## 独立交接

各阶段的独立取证和签收入口统一登记在[方向计划](../plan.md)，按[验收门禁](../../../governance/workflow.md)核验。
