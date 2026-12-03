# RabbitMQ 07 独立审核

审核员 `rabbitmq-07-auditor`，2026-12-03。受审分支 `lab/rabbitmq-07-consumer-ack-window`，预注册设计 `bcb932e`，实跑提交 `f842adb`，审核期文档修正 `fba42d6`。

decision PASS

## 静态审查

| 核对项 | 结论 |
| --- | --- |
| 控制变量 | 两组以相同配置的空 durable Quorum 队列、独立 SQLite 计数、持久消息 `order-001` 与 手动 ACK 和 prefetch 1 起步。每组只调用一次 `basic_publish`，开启 `mandatory` 并要求一条发布 ACK。首消费者和替代消费者运行共同的事务更新函数，唯一改变的是发送消费 ACK 与终止首消费者的先后关系。 |
| 数据库与 Broker 屏障 | 首消费者检查消息 ID、消息体，提交一次 SQLite 更新后向父进程发标记。父进程另开连接读得计数 1，再在两组分别观察到 `Ready=0, Unacked=1, Consumers=1`。A 在 0/1 时终止。B 发送 ACK 后继续轮询，等到 `Ready=0, Unacked=0, Consumers=1` 才终止。Broker 统计采样会滞后，因此以观测到的状态转换取证。 |
| 进程与替代交付 | `proc_open` 用参数数组创建真实 PHP worker，父进程核对事件组别和 PID，通过该子进程的句柄发送信号 9，等到 `running=false`、`signaled=true` 和 `termsig=9`。随后独立启动替代进程，订阅成功后用单调时钟观察 3 秒，记录实际交付的 ID、`redelivered`、事务计数和手动 ACK。结束后父进程再次独立读取 SQLite 并观察队列 0/0。 |
| 五步与隔离 | [入口](../run.sh) 检查 Compose 项目是否由其他实验数据目录占用，`up` 有真实 AMQP 确认和消费就绪。镜像摘要、2 CPU、1 GiB、回环端口保持固定，vhost 和数据单独隔离。`reset` 删除本题两个队列和 SQLite 文件，复跑容器 ID 不变。`down` 仅使用本项目和本题目录。[检查记录](auditor-01/checks.txt) |
| 原理与适用范围 | 按 RabbitMQ 手动确认语义，连接关闭时未 ACK 的交付可回队列。SQLite 更新已提交并被独立连接读到，重投时再次执行增量更新。结果限 RabbitMQ 4.3.4、单节点单消费者、该进程退出时点和无幂等更新。B 组证据覆盖已订阅后 3 秒且队列最终为空。业务去重建议是工程推论，本轮不测去重实现。[RabbitMQ 自动重新入队](https://www.rabbitmq.com/docs/confirms#when-consumers-fail-or-lose-connection-automatic-requeueing) · [SQLite 事务](https://www.sqlite.org/lang_transaction.html) |

已核对预注册设计和共享 Compose 未变。文档修正删除重复的待归档占位，并明确归零指标为 Broker 的 Ready 和 Unacked。试验代码、配置和已归档实施证据保持一致。

## 独立复跑

[启动前](auditor-01/preflight.txt) 项目无容器、网络、卷、监听或旧数据。[独立启动](auditor-01/up.txt) 走真实协议探针。审核环境为 ARM64 RabbitMQ 4.3.4、Erlang/OTP 27.3.4.15、PHP CLI 8.4.26、php-amqplib 3.7.5 与 SQLite 3.53.4。审核实例 ID 以 `baad61afd2ba` 开头，实施实例为 `75ab61b6987e`。两批分别保持自身容器 ID，复位后确实重建空队列和零计数。[环境记录](auditor-01/environment.txt)

| 观测 | 实施两轮与独立审核两轮 |
| --- | --- |
| 首次发布及业务提交 | 每组仅发布一次并有正向发布确认，Return 为 0。首交付 `order-001` 的 `redelivered=false`，父进程独立读到首次提交计数 1。 |
| A，消费 ACK 前终止 | 四轮 Broker 状态均为 0/1，首消费者实际被信号 9 终止。替代进程均在观察窗口内收到 1 条相同 ID 的重投，`redelivered=true`，更新后发送 ACK。最终 SQLite 计数 2。 |
| B，Broker 处理消费 ACK 后终止 | 四轮从 0/1 变为 0/0 后，首消费者才实际被信号 9 终止。替代进程均在 3 秒内交付 0，SQLite 计数 1。 |
| 最终状态 | 8 个对照组的队列 Ready/Unacked 最终均为 0/0，8 次终止和 4 次重投可按真实 PID 及 ID 对账。 |

[独立首跑](auditor-01/fresh.txt) · [独立同实例复位](auditor-01/after-reset.txt) · [四轮逐项对账](auditor-01/comparison.txt)

`./run.sh down` 后，项目容器、网络、卷、13656/13672 监听、独立数据目录和 8 个审核 PHP 子进程均不存在。[清理日志](auditor-01/cleanup.txt) 归档仅移除尾随空白。Bash/PHP 语法、Compose 配置、Composer 常规校验与平台依赖均通过。Composer 常规校验提示本实验使用精确的 php-amqplib 版本约束。[检查记录](auditor-01/checks.txt)
