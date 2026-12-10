# MySQL 与 RabbitMQ · 01 事务 Outbox 与故障恢复

订单与待发事件同事务提交使发布进程退出后仍可恢复，同一事件的两次发布在消费事务中由唯一键挡住一次，实测入账金额为 `(2 次交付 − 1 次唯一键冲突) × 100 分 = 100 分`。[空实例首跑](results/executor-01/fresh.txt) · [同实例复位重跑](results/executor-01/after-reset.txt)

本题是 L2 机制实验，分别观察 MySQL 的事务可见性、RabbitMQ 的 Publisher Confirm 和队列状态，以及消费事务的提交、唯一键冲突与 ACK。[运行前设计](design.md)

## 环境配置

使用 Docker Compose 项目 `lab-scenario-transactional-outbox`，实测 Docker Desktop Linux arm64。PHP 8.4.28 以 CLI 方式运行，使用 PDO MySQL 和 php-amqplib 3.7.5。MySQL 8.4.13 使用 InnoDB，RabbitMQ 4.3.4 使用专用 vhost `outbox-lab`。容量上限分别为 PHP 1 CPU / 512 MiB、MySQL 1 CPU / 768 MiB、RabbitMQ 2 CPU / 1 GiB。MySQL 与 RabbitMQ 各用一个项目独享的临时卷，服务通过内部网络访问，宿主机端口映射为空。[Compose](compose.yaml) · [Dockerfile](Dockerfile) · [Composer 锁定依赖](composer.lock) · [实测环境](results/executor-01/environment.txt)

`up` 以实验账户执行 PDO 查询，并用同一 vhost 完成临时队列的发布确认、取件和 ACK。构建阶段会运行 `php -l`、检查 Composer 平台依赖并加载 AMQP 类。首次构建需要镜像和 Composer 依赖的网络访问。[构建输出](results/executor-01/build.txt) · [就绪探针](results/executor-01/fresh.txt)

## 测试代码

[experiment.php](experiment.php) 依次执行 A、B、C 和回滚探针。各组用独立订单 ID 和事件 ID，每笔金额均为 100 分。各组开始时独立查询该组在四张表中的状态，并验证同一个持久 Classic 队列 `order-created` 处于空队列状态。出站消息使用持久化属性、默认交换机、固定 routing key 和 `mandatory`，等待全部确认和 Return。Relay 只查本组的 `sent_at IS NULL` 记录，确认后更新 `sent_at`。

三个生产进程都在提交后通过独立控制管道报告边界并阻塞。C 组首个 Relay 也在收到发布确认后阻塞。父进程按 PID 发出 SIGKILL 并检查实际终止信号，再用新建的 PDO 和 AMQP 连接重查可见状态。单个消费者逐条手动确认，先插入 `processed_events` 主键，再写 `ledger`。消费事务提交或重复插入回滚之后才发送消费 ACK。流水表允许同一个事件 ID 出现多行，去重效果由事件主键提供。[数据库结构](schema.sql)

## 运行命令

```sh
cd scenarios/transactional-outbox/01-transactional-outbox
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

`seed` 声明持久队列并检查数据库和队列初始为空。生产进程在各组运行时创建该组业务输入。复位时清空本题数据并删除本题队列，Docker 容器与已归档结果保留。[五步入口](run.sh) · [复位日志](results/executor-01/after-reset.txt)

## 预期现象

- A 组在订单提交、直接发布前终止，受测恢复流程从本组 Outbox 查不到事件，队列不出现该事件。
- B 组在相同位置终止。订单和待发行均可见，Relay 恢复一条有效交付和一笔入账。
- C 组在 B 的基础上，首次发布收到确认后、持久化发送状态前终止 Relay。此时待发行与队列消息应各有一条，随后同一事件重发并出现一次消费冲突。
- 回滚探针在两个 INSERT 完成后回滚，独立连接应查不到两行，Relay 不发布该事件。

如果 B 无法恢复有效交付、C 重试产生多笔已提交流水，或回滚后留下订单或事件，预期受到反证。缺少真实进程退出、独立状态快照或事件 ID 对账时证据不足。队列初始有消息或 Broker 返回 Nack、Return 或超时时，本轮不能按预注册口径解释。[运行前设计](design.md)

## 真实运行结果

2026-12-11（UTC+8）完成空实例首跑与同实例复位重跑。两轮均得到下表结果。复位清除 3 个订单、2 条 Outbox 记录、2 个消费去重键和 2 笔流水，重建队列后表与队列为空，三个容器 ID 和启动时间保持一致。[首跑](results/executor-01/fresh.txt) · [复位](results/executor-01/after-reset.txt) · [原始事件复算](results/executor-01/recompute.txt)

| 组 | 最终订单 | 最终待发 / 已发送 | 发布 ACK | 队列交付 | 消费 ACK | 去重冲突 | 已提交流水 / 金额 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A 直接发布 | 1 | 0 / 0 | 0 | 0 | 0 | 0 | 0 / 0 分 |
| B Outbox 恢复 | 1 | 0 / 1 | 1 | 1 | 1 | 0 | 1 / 100 分 |
| C Relay 重试 | 1 | 0 / 1 | 2 | 2 | 2 | 1 | 1 / 100 分 |

首跑 C 组中，PID 68 收到 `event-C` 第一次发布 ACK 后由 SIGKILL 终止。随后 MySQL 独立连接 28 读到 `sent_at = NULL`，RabbitMQ 队列 `messages_ready = 1`。PID 69 再次选中这条记录，用相同事件 ID 发布并收到 ACK，更新 1 行，队列达到 2 条待交付。两次交付的 `redelivered` 都是 `false`，第二次插入事件主键得到 MySQL `1062`、SQLSTATE `23000`。消费者回滚第二次事务后仍发送 ACK，最终 Broker 的 ready、unacked 和消费者数均为 0。[首跑 C 组轨迹及 Broker 状态](results/executor-01/fresh.txt)

两轮回滚探针均写入两个未提交行，主动回滚后独立连接查得订单与 Outbox 均为 0，并观察到 Relay 选中 0 行、队列 ready 为 0。[首跑回滚轨迹](results/executor-01/fresh.txt) · [复位回滚轨迹](results/executor-01/after-reset.txt)

`down` 后按项目标签查询，容器、卷和网络均为 0。服务日志中的 MySQL 临时 root 密码已掩码。[服务日志](results/executor-01/container-logs.txt) · [清理记录](results/executor-01/cleanup.txt)

## 原理分析

1. A 和 B 的生产进程都在提交后退出。A 只留下订单，受测 Relay 从本组 Outbox 无法提取待发事件。B 的订单与 Outbox 一起对独立连接可见，Relay 可以重建发布操作。反向探针也符合这项原子性，两个 INSERT 在回滚后都不可见。[生产退出和回滚轨迹](results/executor-01/fresh.txt)
2. 发布 ACK 指向 Broker 对该次发布的确认。MySQL 的 `sent_at` 由后续 SQL 更新负责。第一次确认到状态更新间退出时，两个独立系统同时呈现消息已入队、待发行仍可重试。第二个 Relay 读取同一行，所以沿用相同 `message_id`，队列收到第二份消息。[两次发布和队列观察](results/executor-01/fresh.txt)
3. 消费 ACK 用于确认具体投递。第一次消费把事件键和流水一起提交，第二次因事件主键冲突回滚，两个具体投递都得到消费 ACK。该场景在保留可重试发布的同时，使本库的业务副作用只入账一次。[消费事务轨迹](results/executor-01/fresh.txt)

## 局限

实验覆盖固定版本、单节点 MySQL、单节点 RabbitMQ、单路由、串行 Relay 和一个消费者。A 组的零交付只覆盖受测恢复流程及专用队列。C 组模拟应用进程退出，Broker 与数据库持续运行。顺序保证、多 Relay 并发、Broker 集群故障、数据库 HA、外部系统副作用、去重记录过期和吞吐均需另行验证。

## 面试要点

- **为什么 Outbox 能补发？** 业务提交时持久化了恢复发布所需的事件，事务回滚时订单和事件都不可见。[B 组与回滚探针](results/executor-01/fresh.txt)
- **为什么收到发布 ACK 还会重发？** Broker 确认发布到 MySQL 提交已发送状态之间仍有进程退出窗口，待发记录会被下一进程重新读取。[C 组第一次 Relay 退出](results/executor-01/fresh.txt)
- **为什么两次交付只入账一次？** 两次消息使用相同事件 ID，消费者尝试写同一个事件主键，成功的那次提交主键和流水，重复的那次回滚并确认该次投递。[C 组消费证据](results/executor-01/fresh.txt)
- **容易混淆的信号**。发布 ACK 观察 Broker 的接收结果，消费 ACK 观察客户端对某次投递的确认，业务是否入账由 MySQL 的已提交流水判定。[发布、消费与 SQL 对账](results/executor-01/recompute.txt)

## 独立交接

实施事件和证据见[场景计划](../plan.md)。
