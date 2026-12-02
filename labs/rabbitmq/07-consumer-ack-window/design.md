# 07 业务写入与消费 ACK 之间的退出实验设计

## 实验问题与用户确认范围

消费者把业务写入提交后，如果在 Broker 处理消费 ACK 前突然退出，同一消息是否会重新交付并再次执行业务写入？用户已确认完成后续任务，沿用 RabbitMQ 4.3.4、PHP 8.4 CLI、php-amqplib 3.7.5、AMQP 0-9-1。用 PHP PDO SQLite 本地持久化计数模拟一次可重复的业务副作用。

## 固定环境与输入

- 复用基础 Compose 固定镜像摘要、2 CPU / 1 GiB、项目名 `lab-rabbitmq` 和本方向回环端口 `13656`、`13672`，用本题覆盖文件隔离 vhost 和 `.lab-data/consumer-ack-window/`。每组使用同配置的空 durable Quorum 队列、独立 SQLite 库或独立记录、单消费者、手动 ACK。
- 每组只发布 1 条带稳定 `message_id` 的持久化消息，记录 Publisher Confirm 和 Return，不重发。第一消费者是独立 PHP 进程，实际读到该 ID 后执行相同的 `UPDATE ... SET count = count + 1` 并提交事务。父进程通过明确的进程同步信号与另一 SQLite 连接读出计数 `1`，等待目标队列在 Broker 上满足对应 ACK 状态，然后向已核对 ID 的实验子进程发送 `SIGKILL`。在同一 Broker 实例中确认其已终止，再启动替代消费者。用真实等待及有限期限取证，避免用定时休眠猜测 ACK 是否已处理。
- 两组均记录实际首投 ID、`redelivered`、SQLite 已提交计数、Broker `Ready/Unacked`、子进程 PID 与终止状态。替代消费者在相同的固定窗口内等候交付，实际收到时对同 ID 运行相同业务更新并手动确认。最终从独立 SQLite 连接读取次数，有限轮询核验目标队列清空。

## 控制变量与判据

| 组别 | 唯一改变的变量 | 事前预期 |
| --- | --- | --- |
| A | 业务提交后，发送消费 ACK 前终止 | 终止前 Broker 确认该条仍在未确认状态，替代消费者收到同 ID，`redelivered=true`，业务写入累计 2 次。 |
| B | 业务提交后发送消费 ACK，等待 Broker 侧 `Ready=0, Unacked=0` 后终止 | 替代消费者在固定窗口内交付 0 条，业务写入累计 1 次。 |

固定业务代码、消息、发布次数、初始状态和重启方式。收到客户端“ACK 调用已返回”的标记仍须核对 Broker 侧状态。若替代消费者未启动、Broker 未观察到约定状态或子进程异常退出，应记录为无效证据并保留现场。

## 复跑与适用边界

提供 `up / seed / run / reset / down`。复位保持 Broker 容器 ID，不留未确认消息，只重建本题队列和 SQLite 测试状态。实施与独立审核各采空实例首跑及同实例复位重跑；确定性指标为发布次数、重投 ID、标记和事务计数，进程退出和恢复延迟可漂移。进程崩溃窗口观察限本配置、单消费者和无幂等计数更新。文档说明生产中以稳定消息 ID 配合唯一约束，把去重记录和业务写入放在同一事务提交后再 ACK；这一实践并未由本组对照测量。[RabbitMQ 消费可靠性](https://www.rabbitmq.com/docs/4.3/reliability#data-safety-on-the-consumer-side) · [SQLite 事务](https://www.sqlite.org/lang_transaction.html)
