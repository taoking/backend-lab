# 01 事务 Outbox 与故障恢复 · 运行前设计

用户确认在 PHP 06 签收后验证 MySQL 与 RabbitMQ 的事务 Outbox。使用 PHP CLI、PDO MySQL 与 php-amqplib，沿用 PHP 06 的数据库同事务去重和 RabbitMQ 02、07 的发布确认、业务提交后 ACK 取证方式。深度 L2。

## 问题与固定环境

业务已经提交，发布进程退出后，事件能否恢复？如果 Relay 已收到发布确认，但尚未记下已发送就退出，重复发布会不会重复入账？

- PHP 8.4.28、PDO MySQL、php-amqplib 3.7.5（沿用 RabbitMQ 07 的 Composer lock），MySQL 8.4.13（沿用 PHP 06 的镜像摘要），RabbitMQ 4.3.4 management-alpine（镜像摘要沿用 RabbitMQ 07）。归档命令、镜像摘要及运行版本。
- Compose `lab-scenario-transactional-outbox`。PHP 1 CPU / 512 MiB、MySQL 1 CPU / 768 MiB、RabbitMQ 2 CPU / 1 GiB。服务仅使用项目内部网络，无宿主端口。数据库、vhost、队列和临时存储属于本场景。每臂启动前清空或隔离表记录和队列，使用同一拓扑和相同的单笔业务，仅业务 ID 与事件 ID 随组区分。
- 使用持久化消息、固定路由及持久队列，`mandatory` 且等待 Publisher Confirm。每次发布记录实际事件 ID、ACK、Nack 和 Return；仅有 ACK 且无 Return 才能标记已发送。使用同一单消费者处理逻辑，在一个 InnoDB 事务里先写事件唯一键再写业务流水，提交成功或确认重复并回滚后才发消费 ACK。Relay 每轮只处理本臂存在的待发事件，使用第二个进程重试。

## 对照和观测

| 组 | 故障边界与恢复 | 预期状态 |
| --- | --- | --- |
| A 直接发布 | 业务事务提交后、第一次发布前终止生产进程。运行可用的恢复步骤，观察专用队列 | 订单 1、待发记录 0、发布确认 0、消费入账 0 |
| B Outbox 恢复 | 订单与待发事件同事务提交，在同一位置终止生产进程。启动 Relay，发布确认后更新待发状态 | 退出后订单 1、待发 1、队列空；恢复后发布确认 1、已发送 1、同一事件入账 1 |
| C Relay 重试 | 与 B 相同，但在第一次收到发布 ACK 后、提交已发送标记前终止 Relay。保持消费者未启动，另开 Relay 进程处理同一待发行 | 第一次确认后待发仍为 1、队列已有 1 条。重启后同事件 ID 累计两次确认和两次交付，最终已发送 1、成功入账 1、去重冲突 1 |

A/B 只改变生产端是否把事件写入业务事务，B/C 只改变 Relay 在发布确认后是否被终止。恢复轨迹按事件 ID 对齐业务事务提交、进程身份和实际退出状态、独立连接查询 Outbox、Broker 生产确认与队列状态、消费者唯一键冲突与已提交流水；分别记录发布确认和消费 ACK。用可观察的控制信号定位两次进程终止，确保目标进程停在相应边界。观察者重查退出状态及可见数据，不能只依赖应用自己打印的边界标记。

加一条同事务回滚探针。在另一笔测试订单与事件完成 INSERT、提交前主动回滚，独立连接重查两行均不存在，再运行 Relay 验证未发布。探针使用独立 ID，和主对照分别对账。

## 判据与复跑

在确认故障边界、就绪状态及有效发布路径后，如果 B 没有恢复一次有效交付，或 C 重试后同事件出现两笔已提交业务流水，假设受反证。确认回滚后遗留订单或事件也反驳原子性预期。若缺少进程死亡证据、独立 SQL 快照、发布确认记录或事件 ID 对账，或出现意外 broker 拒绝/Return/超时、队列预先含消息，则保留批次并标为证据不足。A 组观察的是受测实现的恢复步骤和专用队列，报告实际观测范围。

实施者实跑空环境首轮和同实例复位轮，审核员独立运行空实例一轮并核对复位材料。只比较状态和计数，记录背景负载与实际时序。结论限于受测拓扑、单 Relay、单路由和同库事务中的消费副作用；顺序保证、多 Relay 并发、Broker 集群故障和外部副作用均需各自验证。

[发布确认和路由基线](../../../labs/rabbitmq/02-publisher-routing/README.md) · [消费 ACK 基线](../../../labs/rabbitmq/07-consumer-ack-window/README.md) · [PHP 06](../../../labs/php/06-queue-idempotency/README.md) · [事务 Outbox](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html)
