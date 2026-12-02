# RabbitMQ 02 · 发布确认与路由退回

PHP 发布者收到 Publisher Confirm 的 ACK 时，消息有没有路由到队列？本实验固定一条没有匹配绑定的路由键，只切换 `mandatory`。[预注册设计](design.md)

## 环境配置

- Docker Compose 启动 RabbitMQ 4.3.4 单节点，2 CPU、1 GiB，项目名 `lab-rabbitmq`。AMQP 和管理端口分别绑定 `127.0.0.1:13656` 和 `127.0.0.1:13672`。[基础编排](../_env/compose.yaml)
- 本题覆盖配置只换默认 vhost 和 Broker 数据目录，分别为 `publisher-routing`、`labs/rabbitmq/.lab-data/publisher-routing`。独占本方向 Compose 项目，`up` 和 `down` 会核对运行实例的挂载是否属于本题。[覆盖配置](compose.override.yaml)
- 宿主机使用 PHP 8.4 CLI、Composer、`mbstring` 和 `sockets`，经 AMQP 0-9-1 操作 RabbitMQ。php-amqplib 固定为 3.7.5。就绪探针实际登录本题 vhost 并打开一个 AMQP 通道。[依赖锁文件](composer.lock) · [环境证据](results/executor-01/environment.txt)

## 测试代码

[experiment.php](experiment.php) 声明持久化 direct 交换机 `lab02.orders`，仅将 `order.ready` 绑定到 durable Classic 队列 `lab02.target`。A、B 使用相同消息 ID、载荷及无匹配绑定的 `order.unbound`，区别是 `mandatory`。C 以匹配的路由键提供正向校验。

每组通过独立发布通道串行发送一条持久化消息，等待 Confirm，记录 ACK、NACK 和 Return 的真实回调顺序。代码最多等待 Confirm 5 秒，确认后继续观察约 250 毫秒。随后通过独立消费通道同步 `basic.get`，记录是否实际交付。C 的消息校验 ID 和载荷，通过后手动 ACK 并再次获取以核对空队列。[五步入口](run.sh)

## 运行命令

```sh
cd labs/rabbitmq/02-publisher-routing
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

`seed` 建立拓扑并要求目标队列为空，`run` 再核对实验交换机的唯一绑定。`reset` 删除本题交换机和队列，保留容器。执行中断后，可用 `reset` 和 `seed` 重建输入。`down` 移除本题容器、网络、临时卷和数据目录。

## 预期现象

无法路由时 A 预期收到发布 ACK，B 预期先收到 `basic.return`（312 `NO_ROUTE`），再收到发布 ACK。A、B 的队列获取预期均为空。C 预期收到发布 ACK、队列交付同 ID 的 1 条消息。[预注册判据](design.md#对照与预期)

## 真实运行结果

2026-12-02，在 Darwin arm64、PHP 8.4.26、php-amqplib 3.7.5 和 RabbitMQ 4.3.4 上执行空实例首跑和同实例复位重跑。复位后交换机绑定与队列列表均为空，重新初始化后两轮数据一致。Docker 进度行的行尾空白已整理。[首跑](results/executor-01/fresh.txt) · [复位重跑](results/executor-01/after-reset.txt)

| 组 | 真实发布回调 | 目标队列的真实交付 |
| --- | --- | --- |
| A 无匹配绑定、mandatory=false | ACK（序号 1） | 0 条 |
| B 无匹配绑定、mandatory=true | Return 312 `NO_ROUTE`（序号 2）→ ACK（序号 3），同为 `unroutable-001` | 0 条 |
| C 有匹配绑定、mandatory=true | ACK（序号 4） | 1 条 `routable-001`，载荷正确、消费 ACK，追加获取为空 |

两轮共采集 6 个发布 ACK、2 个 Return、0 个发布 NACK 和 2 条实际交付。清理后 Compose 项目无容器、网络或卷，绑定数据目录已移除，两个宿主端口均无监听。[清理输出](results/executor-01/cleanup.txt)

## 原理分析

在本实验的无匹配绑定场景，交换机完成路由判定后仍发送发布 ACK。开启 `mandatory` 时，客户端在发布 ACK 前收到同一条消息的 Return。发布端需要同时记录 Confirm 和 Return，并用消息 ID 关联，才能从 B 的两个回调判断发布已确认但未进入队列。C 进一步用真实队列读取证明了匹配绑定的交付路径。[首跑回调与交付](results/executor-01/fresh.txt) · [RabbitMQ 发布确认时机](https://www.rabbitmq.com/docs/confirms#when-will-published-messages-be-confirmed-by-the-broker)

证据限于单节点、有意安排的 direct 路由和 AMQP 0-9-1。消费崩溃、Broker 故障、持久化故障及再次投递属于独立验证范围。

## 面试要点

- **发布 Confirm 的 ACK 能证明进入队列吗？** A 和 B 都收到 ACK，实际获取均为空。消息是否可路由需要结合 Return 和交换机绑定判断。[首跑](results/executor-01/fresh.txt)
- **Return 和 ACK 能对应同一条消息吗？** B 的 Return 312 和发布 ACK 均为 `unroutable-001`，回调顺序为 Return 在前。[复位重跑](results/executor-01/after-reset.txt)
- **怎样确认正常投递路径？** C 通过实际 `basic.get` 读到正确 ID 与载荷，消费 ACK 后再次获取为空。[首跑](results/executor-01/fresh.txt)

## 独立交接

`rabbitmq-02-executor` 已执行空实例首跑、同实例复位重跑与资源清理。独立复跑可从上方五步入口启动，原始输出在 [实施批次](results/executor-01/) 中。
