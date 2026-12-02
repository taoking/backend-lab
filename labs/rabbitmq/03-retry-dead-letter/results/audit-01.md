# RabbitMQ 03 独立审核

2026-12-03（新加坡时间），审核员 `rabbitmq-03-auditor`，受审提交 `cb5bbb8c9f1f85f3b2e2402e09e93bca5611d877`。

decision PASS

## 实现与原理核对

| 核对项 | 审核发现 |
| --- | --- |
| 对照与拓扑 | 两组在同一个专用 vhost 内串行运行。组前 Broker 输出确认相同的 Quorum 源队列、投递上限 3、延迟重试关闭、唯一死信绑定、两队列均为空且无消费者、无生效策略。两组均发布一条持久化的 `poison-001`，载荷均为 `order-001`，真实 Confirm 回调验得同 ID 的一条 ACK。 [预注册设计](../design.md) · [实现](../experiment.php) · [独立首跑](auditor-01/fresh.txt) |
| 协议交互 | 两组各用一个手动确认订阅，`prefetch=1`。组内保持订阅开放，分别执行单条 `basic.nack(requeue=true, multiple=false)` 和 `basic.reject(requeue=true)`。两组同样受 8 次重投响应和源队列 3 秒观测窗口约束。若交付至第 9 次，通用分支发送清理 ACK。依赖库的消息方法把当前交付标签和参数交给对应的 AMQP 方法。 [PHP 实现](../experiment.php#L123-L184) · [记录](auditor-01/after-reset.txt) |
| 死信交付及观测边界 | 独立通道用同步 `basic.get` 轮询，记录实际交付、原始载荷及 Broker 提供的 `x-death`，随后确认死信。两组均在轮询结束后才取消源订阅。2 秒预算约束轮询循环，单次同步调用受 RPC 超时约束。源观测窗口结束、空轮询、协议异常和第 9 次清理 ACK 有独立处理路径。 [PHP 实现](../experiment.php#L165-L236) · [首跑](auditor-01/fresh.txt) |
| 计数语义 | 4.3 计数表与两种响应的实测头字段一致。4.3.4 源码先累加相应计数，再按 `DeliveryCount > DeliveryLimit` 判断死信。因此 B 第 4 次交付可见失败计数 3，随后第 4 次 `reject` 触发 `delivery_limit`。同一队列和原因的一次死信在目标队列对应一条 `x-death` 记录，`count=1`。 [4.3 投递计数](https://www.rabbitmq.com/docs/4.3/quorum-queues#when-is-delivery-count-incremented) · [4.3.4 源码](https://github.com/rabbitmq/rabbitmq-server/blob/v4.3.4/deps/rabbit/src/rabbit_fifo.erl#L2249-L2256) · [4.3 死信字段](https://www.rabbitmq.com/docs/4.3/dlx#dead-lettered-effects-on-messages) |
| 环境与外推边界 | 合并 Compose 配置的镜像摘要、专用 vhost、单一绑定挂载及两个回环端口符合设计，实际容器为 2 CPU、1 GiB。PHP 8.4.26 和 php-amqplib 3.7.5 与实施一致。实验结论限 RabbitMQ 4.3.4、单节点 Quorum、AMQP 0-9-1，本次测量基于单消息和单订阅。业务幂等、故障恢复及死信转发可靠性需要各自的验证。 [环境](auditor-01/environment.txt) · [实验说明](../README.md#原理与应用) |

## 独立复跑

审核容器 `7410036980a4` 和实施容器 `d11a21698506` 不同。审核和实施各自的复位前后容器 ID 均一致，复位后重新声明的源队列和死信队列为空。审核启动前和下线后核对项目容器、网络、卷、本题数据目录和回环监听均为空。启动与清理日志仅整理了 Compose 状态行的尾部空格。 [启动前检查](auditor-01/preflight.txt) · [启动](auditor-01/up.txt) · [独立首跑](auditor-01/fresh.txt) · [独立复位](auditor-01/after-reset.txt) · [清理](auditor-01/cleanup.txt)

| 组别 | 四轮各轮源交付 | 获取计数 | 失败投递计数 | 四轮各轮实际死信 |
| --- | ---: | --- | --- | --- |
| A `basic.nack` | 9，8 次重投响应后用清理 ACK 结束 | 首次缺失，随后 1 至 8 | 9 次均缺失 | 0 条 |
| B `basic.reject` | 4，发出 4 次重投响应，源观测窗口结束 | 首次缺失，随后 1 至 3 | 首次缺失，随后 1 至 3 | 1 条 `poison-001`，载荷一致，`x-death.reason=delivery_limit`、`queue=lab03.source`、`count=1` |

逐条解析四轮原始日志中的 JSON 记录，拓扑、发布 ACK、消息 ID、源交付与响应的先后、`redelivered`、两个计数头、终止方式和实际死信逐项一致。死信时间和空轮询次数允许波动。审核首跑与复位轮均在读到 B 组死信后完成 ACK，死信观测窗口内无额外交付。 [四轮比对](auditor-01/comparison.txt)

## 检查命令与结果

- `bash -n run.sh`、`php -l experiment.php`、`composer validate --no-interaction`、`composer check-platform-reqs` 均退出 0。Composer 提示精确版本约束，符合本实验依赖锁定需要。
- `docker compose -f ../_env/compose.yaml -f compose.override.yaml -p lab-rabbitmq config --quiet` 退出 0。使用 `config --format json` 和 `docker inspect` 核对配置与容器实际属性。
- `./run.sh up`、`./run.sh seed`、`./run.sh run`、`./run.sh reset`、`./run.sh seed`、`./run.sh run`、`./run.sh down` 均退出 0。启动前与清理后，`docker compose -p lab-rabbitmq ps -a` 和项目标签查询无容器、网络或卷，`lsof -nP -iTCP:13656 -iTCP:13672 -sTCP:LISTEN` 无监听，本题数据路径不存在。
- `python3 -` 逐条解析四轮原始 JSON 并进行确定性字段比对，退出 0。根目录 `python3 -m unittest discover -s scripts -p 'test_lab.py'` 通过 10 项。
- 根目录 `git diff --exit-code main -- labs/rabbitmq/01-queue-types labs/rabbitmq/02-publisher-routing labs/rabbitmq/_env` 退出 0。 `python3 scripts/lab.py --base cb5bbb8` 和 `git diff --cached --check` 通过。
