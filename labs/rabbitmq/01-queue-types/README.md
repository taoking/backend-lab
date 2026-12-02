# RabbitMQ 01 · 队列类型与 ACK 后重读

消费者成功处理并手动 ACK 后，新的订阅者还能否收到同一批消息？本题在同一 AMQP 0-9-1 客户端下对照 Classic、Quorum 和 Stream。[预注册设计](design.md)

## 环境配置

- Broker 使用单节点 RabbitMQ 4.3.4，镜像和摘要固定，容器上限为 2 CPU、1 GiB。AMQP 端口为 `127.0.0.1:13656`，管理界面为 `127.0.0.1:13672`，Compose 项目为 `lab-rabbitmq`。[共享编排](../_env/compose.yaml)
- 宿主机安装 Docker Compose、PHP 8.4 CLI、Composer 以及 PHP 的 `mbstring`、`sockets` 扩展。实验安装并使用锁文件中的 php-amqplib 3.7.5。实跑宿主机为 Darwin arm64，PHP 版本为 8.4.26。[依赖锁文件](composer.lock) · [环境记录](results/executor-02/environment.txt)
- Broker 使用专用 vhost `queue-types`，本地凭据随 Compose 配置。就绪探针用同一 PHP 客户端登录该 vhost、打开 AMQP 通道并完成一次 QoS 请求。

## 测试代码

[experiment.php](experiment.php) 固定发布和消费流程。三组分别将 `x-queue-type` 设为 `classic`、`quorum`、`stream`。每组发布一批编号 001–100 的持久化消息，等待 Publisher Confirm 并记录 NACK 和 Mandatory Return。每次订阅使用一条新的 TCP 连接，经 `basic.consume`、逐条手动 ACK 和每消费者 `prefetch=20` 接收消息。Stream 的两个订阅都指定 `x-stream-offset=first`。

[run.sh](run.sh) 串行启动每组的 A、B。A 完成取消订阅和协议关闭后，Classic 与 Quorum 还需在 Broker 侧看到 ready 和 unacknowledged 都为零。脚本最多采样 10 次，相邻样本等待 1 秒，每次命令超时 5 秒。B 成功订阅后使用 5 秒窗口，Stream 收齐后仍等待窗口结束以捕捉额外交付。

## 运行命令

```sh
cd labs/rabbitmq/01-queue-types
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

`seed` 先校验专用 vhost 中没有队列。重复实验或部分执行中断后，先用 `reset` 删除本题的三条队列，再重建消息。 `down` 释放本项目容器、网络和 Broker 临时数据。Composer 依赖保留在 Git 忽略的 `vendor/` 中。

## 预期现象

三组的 A 都应收到并 ACK 100 个不同消息 ID。Classic 和 Quorum 的 B 应在窗口内收到 0 条。Stream 的 B 应从最早保留的位置读到与 A 相同的 100 个 ID。[预注册判据](design.md#观测与判据)

## 真实运行结果

2026-12-02，RabbitMQ 4.3.4。恢复后的空实例首跑与同容器复位重跑得到相同的消息 ID 和计数。两轮每组均收到 100 条发布确认，NACK 和 Mandatory Return 均为零。

| 队列 | 两轮各自的 A 接收 / ACK | A 关闭后 Broker ready / unacknowledged | 两轮各自的 B 接收 / ACK |
| --- | --- | --- | --- |
| Classic | 100 / 100 | 0 / 0 | 0 / 0 |
| Quorum | 100 / 100 | 0 / 0 | 0 / 0 |
| Stream | 100 / 100 | 以订阅重读验证 | 100 / 100（相同 ID 001–100） |

两轮 B 都成功打开了独立订阅，随后在 5 秒观察窗口内正常超时。Stream 在第二次订阅仍交付了 A 已确认的 100 个 ID，日志中的 `redelivered_ids` 为空。[空实例首跑](results/executor-02/fresh.txt) · [复位重跑](results/executor-02/after-reset.txt)

最初一批在 Quorum 的 A 关闭后只取了一次 Broker 计数，读到 ready=100、unacknowledged=0，稍后同实例复查变为 0/0。恢复后的两轮都记录了从 100/0 到 0/0 的采样。原始批次保留，最终一次清理确认容器、网络、数据目录和端口均已释放。[失败诊断](results/executor-01/diagnosis.md) · [清理](results/executor-02/cleanup.txt)

## 原理分析

Classic 和 Quorum 都把成功确认的投递从待处理状态移出。本实验将客户端的 ACK 步骤、Broker 计数和新订阅的实际交付串联起来，观察的是数据的可消费性。磁盘空间何时回收属于存储实现问题。[消费确认](https://www.rabbitmq.com/docs/confirms) · [Quorum 存储](https://www.rabbitmq.com/docs/4.3/quorum-queues)

Stream 的消息留在追加日志中。AMQP 0-9-1 下的 ACK 推进本次订阅的交付信用，`x-stream-offset` 决定新订阅从哪个位置开始。B 从当前最早保留的位置开始，因此得到与 A 一样的 ID。保留窗口之外的历史无法通过指定偏移重读。[Stream 消费和保留](https://www.rabbitmq.com/docs/streams#consuming)

需要回放或让新订阅者建立历史视图的业务，应在评估 Stream 时同时确定保留窗口和订阅位点。本题的观察范围是单节点、固定输入和消费语义。多节点故障、磁盘回收和吞吐需要各自的对照。

## 面试要点

- **工作队列 ACK 后新消费者会收到什么？** 本次 Classic 和 Quorum 的新订阅在可观测的空队列状态收到了 0 条。[空实例输出](results/executor-02/fresh.txt)
- **Stream ACK 后怎样重读？** 连接一个新订阅，从所需的保留偏移开始。本次 `first` 重读了全部 100 条，重投标志为空。[复位后输出](results/executor-02/after-reset.txt)
- **Quorum 的计数能否用于即时断言？** 本次 A 结束后的初次计数尚未归零。判断时应同时核对协议完成、计数随后收敛以及新订阅收到的实际数据。[失败诊断](results/executor-01/diagnosis.md)
