# RabbitMQ 05 · Quorum 三副本故障

一条三副本 Quorum 队列的 Leader 停机后，剩余两个副本和只剩一个副本时，发布确认与实际交付会如何变化？恢复多数派后，故障前确认过的消息还能按 ID 找回吗？[预注册设计](design.md)

## 环境配置

需要 Docker Compose、PHP 8.4 CLI、Composer 与 Python 3。PHP 依赖由 [composer.lock](composer.lock) 固定为 php-amqplib 3.7.5。三个节点位于同一个 Compose 网络上，每个节点限制为 2 CPU、1 GiB，统一使用 RabbitMQ 4.3.4 固定摘要镜像。数据目录是 `../.lab-data/quorum-failover/`。AMQP 入口 `127.0.0.1:13656` 对应存活节点 C，`13657` 对应节点 A，仅用于创建队列并把初始 Leader 放在 A。管理端口留在容器网络。启动后用同一个 PHP 客户端完成测试队列声明、发布确认和消费往返，再提示就绪。[Compose](compose.yaml) · [集群配置](rabbitmq.conf)

## 运行命令

在本实验目录执行下列命令。若中途因断言或环境故障退出，可执行 `./run.sh down` 清理再开始。Compose 项目名和端口与其他本方向实验共享，按方向串行运行。

```sh
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

## 测试代码

[run.sh](run.sh) 用 `quorum_status` 核对每组开始时三个 voter 及初始 Leader A，并用 `cluster_status` 验证故障前后实际运行节点。它先用 `seed` 预置 A 组，再由 `run` 执行 A 组。在所有节点恢复后，用同一函数预置 B 组，避免 A 组故障改变 B 组的初始 Leader。复位删除两组实验队列，下一次播种使用同一组三个容器。

[experiment.php](experiment.php) 每组预先发布 5 条持久化消息，记录逐条 Publisher ACK。故障期间对同一预置队列发送带独立 ID 的 `mandatory` 消息，并以另一连接执行一次手动确认的 `basic.get`。每个探针有 10 秒窗口，打印 AMQP 握手、发布请求、Confirm、Return、交付、ACK 或超时。提前收到协议结果时仍保持当时节点状态，待两个窗口结束且探针都已退出后恢复。恢复后发布单独的确认屏障 `after-recovery`，逐条读取并核对剩余 ID。

## 预期现象

| 条件 | 发布探针 | 消费探针 | 恢复后 |
| --- | --- | --- | --- |
| A 组剩余 B、C | 选出新 Leader 后收到路由有效的正向 Confirm | 收到并确认一条种子消息 | 剩余 4 条种子、已确认探针及恢复屏障 |
| B 组只剩 C | 无正向 Confirm，记录实际 NACK、协议错误或超时 | 固定窗口内无消息交付 | 5 条种子及恢复屏障，故障探针 ID 去向另记 |

## 真实运行结果

2026-12-03 在 ARM64 本机的 RabbitMQ 4.3.4 三节点环境执行。PHP 8.4.26 和 php-amqplib 3.7.5 通过同一个存活入口 C 发起每次探针。[环境](results/executor-03/environment.txt) · [首跑](results/executor-03/fresh.txt) · [同实例复位](results/executor-03/after-reset.txt)

| 条件 | 故障期间真实协议结果 | 恢复后实际交付 |
| --- | --- | --- |
| A 组剩余 B、C | 选出新 Leader，故障探针收到 1 个 Publisher ACK，随后实际取到并 ACK `seed-01` | `seed-02` 至 `seed-05`、故障探针 `during-fault`、恢复屏障 `after-recovery` |
| B 组只剩 C | 两次握手成功。发布等满 10 秒未收到确认，`basic.get` 收到 Broker 的 `541 INTERNAL_ERROR`（`nodedown`），交付 0 条 | `seed-01` 至 `seed-05`、故障探针 `during-fault`、恢复屏障 `after-recovery` |

B 组的超时探针实际在恢复后交付。故障阶段发送一次 `during-fault`，恢复阶段发布使用独立的 `after-recovery`，原始交付 ID 可逐条对账。两轮 A、B 共 20 条故障前已确认消息均按预期对账。首跑与复位轮共享同一组容器 ID，最后容器、网络、卷、端口及本题数据目录均清理。[跨轮对比](results/executor-03/comparison.txt) · [清理](results/executor-03/cleanup.txt)

第 1 批在 Leader 表格解析处中止，第 2 批已完成首跑但缺少复位证据。两批保留供诊断，正式结果采用第 3 批。[第 1 批诊断](results/executor-01/diagnosis.md) · [第 2 批诊断](results/executor-02/diagnosis.md)

## 原理分析

三副本队列的多数派为两个 voter。一个节点的 AMQP 会话可以正常建立，队列发布确认和交付仍取决于 Raft 多数派与 Leader。Publisher Confirm 的超时表示客户端在等待窗口内没收到确认，后续可用独立消息 ID 对账。恢复前后对比的范围是保存原有磁盘与队列成员关系的受控停机。RabbitMQ 4.3 的 Khepri 与本题的队列使用同一组三节点，失去多数派可能同时影响元数据的新写入。实验只在预先声明的队列上探测消息进出，且两组均使用同一存活 AMQP 入口。本题记录选出新 Leader 后的协议结果，选主停顿和最大恢复时间需另设测量。[Quorum 官方参考](https://www.rabbitmq.com/docs/4.3/quorum-queues#quorum-queue-behaviour) · [多数派与 Khepri](https://www.rabbitmq.com/docs/4.3/partitions#raft-and-the-online-cluster-majority-requirement)

生产排障可以先查目标队列的实际成员与 Leader，再从真实客户端验证确认和交付。恢复节点应携带原有数据，在看见 Broker 上线之外还要确认目标队列具备多数派。对未确认发布用稳定消息 ID 追踪，由消费端按业务键幂等处理。

## 面试要点

- 三副本 Quorum 允许一个副本停机。队列 Leader 停机时，余下两个节点可选出新 Leader 并继续确认发布和交付。[首跑证据](results/executor-03/fresh.txt)
- 客户端还能连上 Broker 时应如何定位队列故障？先核对目标队列的 Leader 与 voter，随后用 `mandatory`、Publisher Confirm 和实际交付看端到端结果。[两组对比](results/executor-03/comparison.txt)
- 发布 Confirm 超时后如何处理？保留原消息 ID 作为对账键，重试时保持业务身份稳定，避免确认丢失或超时造成重复写入。[超时后按 ID 复核](results/executor-03/fresh.txt)
