# 01 队列类型对照实验设计

## 实验问题

消费者已成功处理并手动 ACK 后，新的消费者还能否读取同一批消息？用户认可 Classic、Quorum、Stream 的三组对照，并指定 PHP 客户端。实验使用原生 PHP CLI 和 php-amqplib，通过同一 AMQP 0-9-1 连接方式观察三种队列。

## 环境与控制变量

- RabbitMQ 单节点，镜像 `rabbitmq:4.3.4-management-alpine@sha256:09b39ca8a3e884e91cab8842cd41264de21aab0625e1f1d016a9a3135ba590ef`，容器上限 2 CPU、1 GiB。Compose 项目名为 `lab-rabbitmq`，AMQP 使用 `127.0.0.1:13656`，管理界面使用 `127.0.0.1:13672`。使用专用实验 vhost 和队列，持久化临时数据位于本方向的 `.lab-data/`。
- PHP 8.4 CLI（本机预检为 8.4.26），Composer 锁定 `php-amqplib/php-amqplib` 3.7.5 及传递依赖。留存实际 PHP、客户端和 Broker 版本、镜像摘要及容器标识。
- 基线为 `x-queue-type=classic`，对照分别为 `quorum` 和 `stream`。所有组均为 durable、非 exclusive、非 auto-delete，在无额外策略的专用 vhost 每组发布同样的 100 条持久化消息（ID 001–100），开启 Mandatory 和 Publisher Confirm，记录确认 ID，发布失败或路由返回即判本次证据无效。
- 三组均用 `basic.consume`、手动逐条 ACK 和相同的 per-consumer prefetch（20）。Stream 两次订阅均显式指定 `x-stream-offset=first`，用其协议参数指定最早保留位置。轮内保持同一消息内容、发布顺序及先确认后重订阅的步骤，两次订阅之间停止发布。

## 观测与判据

1. 订阅者 A 收齐 100 条消息并逐条 ACK，在第一通道完成取消订阅和关闭的协议往返后才进入第二次订阅。Classic 与 Quorum 再用 Broker 视角确认对应队列的 ready 与 unacknowledged 均为 0，并记录实际计数。
2. 订阅者 B 使用独立连接，并确认订阅成功后观测交付。首轮和重读均记录实际收到的 ID、总条数、ACK 数和重投标志。次轮等待窗口固定为 5 秒，记录是否正常超时和连接／通道异常。对成功重读的 Stream，达到预期数后保留短暂静默窗口以检查额外交付。
3. 首轮应在三组都看到 ID 001–100，无缺失、无重复，并 ACK 100 条。预期第二次订阅为 Classic 0 条、Quorum 0 条、Stream 重读同样的 100 个 ID。第二次订阅任何有效的额外交付、缺失或重复 ID 都会推翻相应预测。连接异常、未完成发布或首轮 ACK、未成功建立订阅等属于试验无效，保留实际证据并定位原因。
4. 空实例首跑、同实例复位重跑和独立审核复跑均按同样口径记录。首轮及重读的消息 ID、计数、Classic 与 Quorum 的清空状态应一致，耗时允许随主机负载变化。复位只清理本题消息和拓扑，清理完成后核对项目容器、网络、数据和端口。

## 适用范围

结论适用于上述版本的单节点和 AMQP 0-9-1 消费语义。Stream 重读发生在数据仍被保留的窗口内。多节点副本故障、存储截断与吞吐测试留作独立课题。

参考 [RabbitMQ Streams](https://www.rabbitmq.com/docs/streams#consuming)、[消费者确认与发布确认](https://www.rabbitmq.com/docs/confirms)、[Quorum Queues](https://www.rabbitmq.com/docs/4.3/quorum-queues) 和 [php-amqplib](https://github.com/php-amqplib/php-amqplib)。
