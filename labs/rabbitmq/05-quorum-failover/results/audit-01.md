# RabbitMQ 05 独立审核

审核员 `rabbitmq-05-auditor`，2026-12-03。受审分支 `lab/rabbitmq-05-quorum-failover`，预注册设计 `bc5f696`，实施提交 `d263b25`。

decision PASS

## 静态审查

| 核对项 | 结论 |
| --- | --- |
| 控制变量 | 两组用同一 [PHP 程序](../experiment.php) 创建 durable Quorum 队列，固定 3 个副本、相同载荷与种子 ID。两组都在三节点就绪后从 A 声明队列并核验初始 Leader 为 A。B 组在 A 组恢复后才声明，不会继承 A 组的选主状态。A 组停 A，B 组同样停 A 再停 B。 |
| 可观测性 | [五步入口](../run.sh) 用结构化 CLI 输出核对三节点、队列 voter 和 Leader，两组发起写入与消费的都是存活节点 C 的回环端口 `13656`，使用独立连接、相同的 10 秒进程窗口，探针退出且窗口结束后才恢复容器。 |
| 取证与判据 | 带 `mandatory` 的发布明确区分 ACK、NACK、路由 Return 和客户端等待超时，单次手动确认消费记录交付 ID、ACK 发送和协议异常。无多数派时，握手成功仅表明入口可达。恢复屏障使用独立 ID，种子、故障探针和屏障可逐条对账。 |
| 环境与五步 | [Compose](../compose.yaml) 固定 RabbitMQ 4.3.4 摘要和每节点 2 CPU / 1 GiB，数据目录与 vhost 按题隔离。`up` 实际完成确认和消费往返，`reset` 删除实验队列并保留容器，`down` 覆盖项目资源与本题数据。语法、编排和依赖核对见 [实际命令与输出](auditor-01/checks.txt)。 |
| 原理和边界 | 三副本需两个 voter。四轮都是在保留磁盘的受控停机后恢复，A 组探针在选出新 Leader 后才运行。B 组以 10 秒窗口衡量当时可用性，客户端超时后的去向以恢复后读回为证据。Khepri 的可用性在此拓扑下可能也受节点数影响，实验使用预建队列和实际消息探针。永久丢盘、网络分区、选主时长和跨机房延迟未测量。[Quorum 队列多数派](https://www.rabbitmq.com/docs/4.3/quorum-queues#quorum-queue-behaviour) · [4.3 Raft 多数派](https://www.rabbitmq.com/docs/4.3/partitions#raft-and-the-online-cluster-majority-requirement) |

## 独立复跑

[启动前](auditor-01/preflight.txt) 项目无容器、网络、卷、端口监听或旧数据。[独立启动](auditor-01/up.txt) 实际完成 AMQP 往返。[环境核验](auditor-01/environment.txt) 的三容器均为 RabbitMQ 4.3.4，镜像 SHA-256 和各节点 CPU/内存限制符合设计，PHP CLI 8.4.26 与 php-amqplib 3.7.5 符合锁定条件。审核实例 a/b/c 分别以 `8aa98e4af693`、`fa14aecb3147`、`390651af4622` 开头，与实施实例 `13d496fbc127`、`603bfc94e43e`、`0f63280bd065` 均不同。审核首跑与复位轮、每次停机与恢复前后都保留各自容器 ID。

| 观测 | 实施首跑、实施复位、审核首跑、审核复位 |
| --- | --- |
| A 组剩余两个 | 4 轮各产生新 Leader、收到 `during-fault` 的正向 ACK，无 Return，实际交付并由消费者发送 ACK 的消息为 `seed-01`。恢复后各取回 `seed-02` 至 `seed-05`、`during-fault` 和 `after-recovery`。 |
| B 组仅剩一个 | 4 轮写读握手均成功，故障期间发布探针等待 10 秒无正向确认，无 Return，`basic.get` 得到 `541 INTERNAL_ERROR`（`nodedown`），交付 0 条。恢复后各读回 5 条种子、此前超时的 `during-fault` 和独立的 `after-recovery`。 |
| 按 ID 对账 | 4 轮每轮 2 组，各组 5 条种子均有 ACK，40 条按首次或恢复时实际交付对账，组内无重复。B 组超时探针只发送过一次，恢复后读回仅证明本次最终被交付，故障时的写入确认仍未知。 |

证据见 [审核首跑](auditor-01/fresh.txt)、[审核复位](auditor-01/after-reset.txt) 和 [四轮原始日志核对](auditor-01/comparison.txt)。执行 `./run.sh down` 后，项目容器、网络、卷、`13656/13657` 监听及本题数据目录均为空。[清理](auditor-01/cleanup.txt)

`composer validate --strict` 因实验有意精确锁定 php-amqplib 3.7.5 而把版本约束提示视作错误，常规 Composer 校验与平台依赖检查均通过，不影响复跑。设计及共享基础编排与设计提交一致。`python3 scripts/lab.py --base d263b25` 与 `git diff --cached --check` 提交前通过。

归档时仅移除终端补齐的行尾空白，保留命令和采样内容。
