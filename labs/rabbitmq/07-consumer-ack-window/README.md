# RabbitMQ · 07 消费者提交后、ACK 前退出

消费者已提交业务事务，如果进程在消费 ACK 前退出，同一条消息还会不会交付？这个实验用真实的进程终止、RabbitMQ 队列状态和 SQLite 持久化计数回答问题。[预注册设计](design.md)

## 环境配置

Docker Compose 启动 RabbitMQ 4.3.4 management-alpine，镜像锁定摘要，使用 2 CPU 和 1 GiB。项目名为 `lab-rabbitmq`，AMQP 与管理端口分别绑定 `127.0.0.1:13656` 和 `127.0.0.1:13672`。本题 vhost 为 `consumer-ack-window`，Broker 数据与业务计数放在 `../.lab-data/consumer-ack-window/` 的独立路径下。[基础编排](../_env/compose.yaml) · [本题覆盖](compose.override.yaml)

客户端使用 PHP 8.4 CLI、PDO SQLite、Composer 与固定版本 php-amqplib 3.7.5。实施环境为 ARM64、PHP 8.4.26 与 SQLite 3.53.4。`up` 通过本题 AMQP vhost 完成实际发布确认、交付和消费 ACK。[环境记录](results/executor-02/environment.txt) · [AMQP 就绪证据](results/executor-02/fresh.txt)

## 测试代码

两组使用相同配置的 durable Quorum 队列，每组发布一条持久消息 `order-001`。第一消费者和替代消费者分别由独立 PHP 进程运行，使用手动 ACK 和 `prefetch=1`。每次真实交付执行同一个 SQLite 事务，将组内计数加 1。[实验实现](experiment.php)

父进程在读到第一消费者的提交标记后，另开 SQLite 连接确认计数为 1。两组均先用 Broker 状态确认 `Ready=0, Unacked=1`。A 组保持待确认，B 组发送 ACK 并继续轮询至 `Ready=0, Unacked=0`。父进程用当前 worker 句柄发信号 9，确认目标实际因该信号退出后启动替代消费者。两组的替代进程均在已建立订阅后观察 3 秒。运行末尾再次核对队列与 SQLite。

## 运行命令

```sh
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

`seed` 声明两条空队列并初始化两条组内计数。`reset` 删除本题队列与 SQLite 文件，保留原容器。`down` 清理本题项目的运行资源和专用数据路径。[五步入口](run.sh)

## 预期现象

A 组在业务提交后、发送 ACK 前终止，预期替代进程收到相同 ID，标记 `redelivered=true`，最终计数为 2。B 组先等 Broker 处理 ACK 再终止，预期替代进程在 3 秒窗口内无交付，最终计数为 1。

## 真实运行结果

2026-12-03 的空容器首跑和同容器复位重跑结果一致。每轮两个测试队列各有 1 次正向发布确认，Return 为 0。两组均独立读到第一次 SQLite 提交后计数为 1，第一消费者真实收到 SIGKILL 并退出。替代消费者均观察 3 秒。

| 组别 | 终止前 Ready/Unacked | 替代消费者 | 最终 SQLite 计数 |
| --- | --- | --- | ---: |
| A，ACK 前 | 两轮均 0/1 | 两轮均交付 1 条相同的 `order-001`，`redelivered=true`，替代消费者发送 ACK | 2 |
| B，观察到 ACK 处理后 | 两轮均 0/0 | 两轮均交付 0 条 | 1 |

每个组运行结束时，Broker 的 Ready 和 Unacked 均为 0，复位前后 Broker 容器 ID 相同。[首跑](results/executor-02/fresh.txt) · [复位重跑](results/executor-02/after-reset.txt) · [逐项对账](results/executor-02/comparison.txt)

首批运行的重定向文件有观测行被覆盖。已归档最小复现及原始输出，表中结论来自第二批完整取证。[首批诊断](results/executor-01/diagnosis.md)

## 原理分析

业务数据库的事务提交和 Broker 处理消费 ACK 有各自的状态。手动确认模式下，第一消费者的连接断开时，Broker 可以重新入队该连接上尚未确认的交付。此时先前提交的 SQLite 更新仍然存在，替代进程收到同 ID 后再次执行相同更新。[RabbitMQ 自动重新入队](https://www.rabbitmq.com/docs/confirms#when-consumers-fail-or-lose-connection-automatic-requeueing) · [SQLite 事务](https://www.sqlite.org/lang_transaction.html)

Broker 的队列计数可能稍晚显示阶段变化。先观察 `Unacked=1`，再让 B 发 ACK 并等 `0/0`，可用状态转换确认本实验的终止边界。客户端的 ACK 调用和 Broker 状态各有原始观测。发布确认也独立记录，用于核对每组只由发布端成功发送一次。

实际服务可以用稳定消息 ID 和数据库唯一约束记录处理结果，把去重记录与业务更新放到同一事务，事务成功后再 ACK。本题实测范围为 RabbitMQ 4.3.4、单节点单消费者、进程终止与无幂等计数更新。生产去重方案、网络分区和恢复耗时需各自验证。

## 面试要点

- 业务事务提交后退出，怎样确认实际产生了重复业务写入？核对重投的消息 ID、`redelivered` 以及数据库两次已提交的结果。[实施首跑](results/executor-02/fresh.txt)
- 如何取证 ACK 边界？两组先独立确认初始提交和 `Unacked=1`，B 组再等 Broker 计数降为 0，然后确认进程被信号 9 终止。[复位实测](results/executor-02/after-reset.txt)
- 为什么日志里只出现一次发布，却可能写两次？发布 ACK 记录 Broker 收到那一次发布。消费 ACK 的状态决定第一笔交付在连接断开后是否可能重投。[原始事件与对账](results/executor-02/comparison.txt)

## 独立交接

本题预注册设计和实施证据已链接到方向计划。独立审核可以用上面的五步入口，从项目资源全空的环境复跑，记录自己的容器 ID 和两组观察。[前置核验](results/executor-02/preflight.txt) · [清理核验](results/executor-02/cleanup.txt)
