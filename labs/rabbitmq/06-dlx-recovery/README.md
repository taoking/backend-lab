# RabbitMQ 06 · 死信路由恢复后能否补投

两种 Quorum 死信策略遇到同一条故障路径。源队列收到拒绝时，死信交换机已经存在，目标队列也存在，但两者之间的绑定还未建立。观察 Broker 处理拒绝、修复绑定后旧消息的去向，以及新消息能否沿同一条已修复路径抵达。[预注册设计](design.md)

## 环境与代码

- 运行环境为单节点 RabbitMQ 4.3.4，复用 [锁定镜像和资源限制](../_env/compose.yaml)，每个实例 2 CPU、1 GiB。[本题覆盖文件](compose.override.yaml) 指定独立 vhost `dlx-recovery` 和数据目录 `.lab-data/dlx-recovery`。AMQP 和管理端口均只绑定回环地址，分别为 `13656` 和 `13672`。
- 客户端为 PHP 8.4 CLI 与 php-amqplib 3.7.5 [锁定依赖](composer.lock)。`up` 使用真实 AMQP 发布确认和消费往返判断就绪。Prometheus 仅从容器网络访问，记录带策略标签的 Quorum 拒绝死信计数。两组均采用 [本题高级配置](advanced.config)，把内部死信消费者的确认等待设为 3000 ms，环境日志保存 Broker 报告的生效值。
- [五步入口](run.sh) 创建并核验每组独立的 Quorum 源队列、direct 死信交换机、durable Classic 目标队列、固定路由键和 `overflow=reject-publish`。唯一对照开关是策略的 `dead-letter-strategy`。使用 [PHP 测试代码](experiment.php) 发布持久化消息，实际获取并拒绝，随后在目标队列手动 ACK 观测到的消息。

## 运行命令

在本目录准备 Docker Compose、PHP 8.4 CLI 和 Composer，依次执行下面这组命令。

```sh
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

`seed` 建立无绑定拓扑。每组运行先采集拒绝计数，确认 `basic.reject(requeue=false)` 引起对应策略计数加 1。B 组另外核验当前运行出现本组源队列的无路由告警。两组均在无绑定时轮询目标 2 秒，再恢复同构绑定。绑定恢复后观测旧 ID 10 秒，然后投递并拒绝不同 ID 的正向对照消息，观测 4 秒。每轮源消息只发布一次。

## 预期现象

| 组别 | 策略 | 恢复前 | 恢复后 |
| --- | --- | --- | --- |
| A | `at-most-once` | 拒绝计数加 1，目标无交付 | 10 秒内没有原 ID，新正向对照可达 |
| B | `at-least-once` | 拒绝计数加 1、Broker 发出无路由告警，目标无交付 | 10 秒内至少读回一条原 ID，新正向对照可达 |

收到的消息均应保留原 ID 和载荷，`x-death` 应记录对应源队列、`reason=rejected` 和 `count=1`。重复交付单独统计。

## 真实运行结果

2026-12-03，本机 ARM64 Docker 上完成空实例首跑和同实例复位重跑。RabbitMQ 4.3.4、Erlang/OTP 27.3.4.15、PHP 8.4.26、php-amqplib 3.7.5，Broker 确认等待配置为 3000 ms，`stream_queue` 已启用。[实测环境](results/executor-02/environment.txt)

| 观察值 | A 首跑 / 复位 | B 首跑 / 复位 |
| --- | --- | --- |
| 恢复前拒绝计数增量 | 1 / 1 | 1 / 1 |
| 恢复前目标交付 | 0 / 0 | 0 / 0 |
| 恢复后 10 秒内旧 ID 交付 | 0 / 0 | 1 / 1 |
| 恢复后新正向对照交付 | 1 / 1 | 1 / 1 |

B 组首跑和复位各出现一条新的无路由告警。绑定恢复后分别在约 655 ms 和 662 ms 读回 `b-original`，计时从绑定成功返回后开始，包含目标轮询间隔。两轮共 8 次实验消息发布确认、0 次 Return，目标实际收到的 6 条均通过 ID、载荷和 `x-death` 校验。B 组旧 ID 在本次有限窗口各交付一条。[首跑](results/executor-02/fresh.txt) · [复位重跑](results/executor-02/after-reset.txt) · [两轮对照](results/executor-02/comparison.txt)

复位清理两组队列、绑定及策略，Broker 容器 ID 保持一致。运行结束后项目容器、网络、卷、两个回环监听和实验数据目录均释放。[清理](results/executor-02/cleanup.txt)

第一批在 A 组恢复绑定前因计数解析中止，修复后使用第二批全新实例完成正式取证。[首批诊断](results/executor-01/diagnosis.md)

## 原理分析

Quorum 的默认死信策略 `at-most-once` 处理拒绝后尝试路由，不等待目标队列的发布确认。空绑定导致本次转发无目标，稍后补齐绑定可以影响新消息。启用 `at-least-once` 时，源 Quorum 通过内部死信消费者转发并等待目标确认。暂时无路由时，内部消费者会重试。这个区分由恢复后的同 ID 实际交付体现，死信计数增量只说明 Broker 已处理拒绝。两组正向对照提供了恢复后路由确实生效的交付证据。[RabbitMQ 4.3 Quorum 死信策略](https://www.rabbitmq.com/docs/4.3/quorum-queues#dead-lettering) · [4.3.4 内部死信消费者](https://github.com/rabbitmq/rabbitmq-server/blob/v4.3.4/deps/rabbit/src/rabbit_fifo_dlx_worker.erl) · [4.3.4 拒绝计数说明](https://github.com/rabbitmq/rabbitmq-server/blob/v4.3.4/deps/rabbitmq_prometheus/metrics.md#dead-letter-global-counters)

生产中可同时核对源队列策略、目标路由、拒绝及确认死信计数，检查积压是否随拓扑恢复下降。目标消费者仍应按业务 ID 幂等处理。测量范围限于 4.3.4 单节点、单目标、正常恢复的缺失绑定，以及实验内缩短的等待值。实际投递延迟受 Broker 调度、定时器相位和轮询间隔影响。多目标、长时间故障与故障切换需要分别验证。

## 面试要点

- 如何判断旧死信有没有补投？先证实 Broker 在故障期间完成拒绝且目标为空，再恢复绑定，并用旧 ID 和 `x-death` 对账。随后用新 ID 验证恢复后的路径。
- 为什么开了至少一次策略还要设 `overflow=reject-publish`？Quorum 源队列启用至少一次死信时需要这个设置，同时应指定死信交换机并启用 `stream_queue` 特性。
- 源队列的 Publisher ACK、死信拒绝计数和目标交付分别说明哪一步？依次对应源队列接受、Broker 处理拒绝、目标消费者收到死信。本实验在三处都留了独立采样。[首跑](results/executor-02/fresh.txt) · [复位重跑](results/executor-02/after-reset.txt)
