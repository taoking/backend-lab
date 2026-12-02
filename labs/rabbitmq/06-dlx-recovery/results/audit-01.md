# RabbitMQ 06 独立审核

审核员 `rabbitmq-06-auditor`，2026-12-03。受审分支 `lab/rabbitmq-06-dlx-recovery`，预注册设计 `390f59d`，实施提交 `943e10e`。

decision PASS

## 静态审查

| 核对项 | 结论 |
| --- | --- |
| 控制变量 | A、B 使用同构 durable Quorum 源队列、direct DLX、durable Classic 目标队列，均采用 `overflow=reject-publish`、相同路由键、同载荷持久消息与单条 `basic.reject(requeue=false)`。队列、交换机与 ID 的组名用于隔离。政策唯一对照项为 `dead-letter-strategy`。 |
| 故障证据 | 两组先核对已声明的交换机暂无目标绑定以及源、目标队列为空。用隔离 Broker 中带对应 Quorum 策略标签的 rejected 计数增量确认拒绝已处理，B 组另等待同一源队列新增一条无路由日志。目标的 2 秒实际轮询在绑定恢复前结束。 |
| 恢复与正向对照 | 恢复同构绑定后，用同一 10 秒窗口记录原消息，随后发布并拒绝不同 ID 的正向对照，用同一 4 秒窗口确认路径生效。单条原 ID 无客户端重发，源队列发布 ACK、拒绝计数与目标实际交付分别取证。交付验证 ID、原载荷及 `x-death` 的对应源队列、`rejected` 原因和 `count=1`。 |
| 五步与隔离 | [入口](../run.sh) 的 `up` 验证真实 AMQP 往返及生效配置，`seed` 记录策略与拓扑，`run` 记录回调、告警、交付及计数，`reset` 删除本题拓扑和策略，`down` 清理项目资源及专用数据。配置使用固定镜像摘要、2 CPU、1 GiB，两个宿主端口均绑定回环，监控抓取留在容器内。[检查记录](auditor-01/checks.txt) |
| 原理和边界 | RabbitMQ 4.3 Quorum 的至少一次死信处理通过内部消费者等待目标确认，暂时无路由时消息保持待转发。本实验将内部发布确认等待从 180000 ms 缩短至 3000 ms，生效值在 Broker 中复核，恢复窗口 10 秒覆盖多个重试间隔。计数增量仅证明拒绝已处理，恢复情况以目标实际交付判定。结果限单节点、单目标、暂时缺失绑定及所测配置。复跑只观测到一份，至少一次策略仍允许重复。[Quorum 死信策略](https://www.rabbitmq.com/docs/4.3/quorum-queues#dead-lettering) · [4.3.4 内部消费者代码](https://github.com/rabbitmq/rabbitmq-server/blob/v4.3.4/deps/rabbit/src/rabbit_fifo_dlx_worker.erl#L84-L110) · [4.3.4 默认配置](https://github.com/rabbitmq/rabbitmq-server/blob/v4.3.4/deps/rabbit/Makefile#L111-L112) · [死信计数口径](https://github.com/rabbitmq/rabbitmq-server/blob/v4.3.4/deps/rabbitmq_prometheus/metrics.md#dead-letter-global-counters) |

设计和共享 Compose 与设计提交一致。[PHP 程序](../experiment.php) 在观察期内记录交付和重复次数，允许保留与假设不同的有效原始结果。审核分别核对方向实验说明中的机制、实测表与发布、拒绝和交付日志。

## 独立复跑

[启动前](auditor-01/preflight.txt) 项目无容器、网络、卷、回环监听或旧数据。[启动](auditor-01/up.txt) 实际完成 AMQP 发布、确认、消费，再验证 Broker 已加载 3000 ms 并启用 `stream_queue`。[环境](auditor-01/environment.txt) 为 ARM64 RabbitMQ 4.3.4、Erlang/OTP 27.3.4.15、PHP 8.4.26 和 php-amqplib 3.7.5。独立容器 ID 以 `78f3ad97007b` 开头，与实施容器 `54e17e392aba` 不同。审核首跑与复位轮的运行前后 ID 均一致。

| 观测项 | 四轮结果 |
| --- | --- |
| 恢复前 | 两组每轮原消息均获源队列发布 ACK，被实际取出并拒绝。相应策略的 rejected 指标均加 1，两组 2 秒窗口均无目标交付。B 组本批首跑与复位的无路由告警分别为 0→1、1→2。 |
| 恢复后旧 ID | 固定 10 秒窗口内，A 四轮均 0，B 四轮均 1，每次为唯一发布的 `b-original`，载荷一致。实施首跑/复位为 654.9/662.2 ms，独立审核首跑/复位为 670.8/670.4 ms。 |
| 新正向对照 | 两组四轮各在 4 秒窗口收到 1 条对应正向对照，旧 ID 没有在本阶段再次交付。 |
| 对账 | 四轮 8 组共有 16 次测试发布获得 ACK，NACK 和 Return 为 0。实际收到 4 条旧消息和 8 条正向对照，共 12 条，ID、载荷及 `x-death` 全部通过。 |

[审核首跑](auditor-01/fresh.txt) · [审核复位](auditor-01/after-reset.txt) · [四轮独立对账](auditor-01/comparison.txt) · [清理](auditor-01/cleanup.txt)

执行 `./run.sh down` 后，项目容器、网络、卷、13656/13672 端口监听和本题数据目录均为空。Shell/PHP 语法、Compose 配置和限制、Composer 配置和平台依赖、Git 空白与治理历史检查均通过。Composer 常规校验提示本实验有意精确锁定 php-amqplib 3.7.5，命令退出码为 0。归档输出移除终端颜色和行尾填充，保留命令、时间与采样内容。
