# RabbitMQ 02 独立审核

2026-12-03（新加坡时间），审核员 `rabbitmq-02-auditor`，受审提交 `85152433938b2b37836c9016163bcab468c17cc8`。

decision PASS

## 实现与证据核对

| 核对项 | 审核发现 |
| --- | --- |
| 对照和拓扑 | A、B 固定同一消息 ID、载荷、交换机及未匹配的路由键，唯一改变 `mandatory`。每组实际发送一次持久化消息。C 使用唯一匹配的路由键校验交付。Broker 输出确认 durable direct 交换机、单一目标绑定、durable Classic 目标队列和空的普通、操作员策略。[设计](../design.md) · [首跑](auditor-01/fresh.txt) |
| 协议回调 | 发布通道逐组开启 Confirm，每组仅有一个待确认发布。php-amqplib 从服务端 ACK/NACK 的投递标签关联待发布消息，Return 监听器接收 Broker 返回的消息及路由字段。测试代码在实际回调内递增序号和记录消息 ID。等待函数传入 5 秒参数，确认后另保留约 250 毫秒的观测窗口。[PHP 实现](../experiment.php) · [回调证据](auditor-01/fresh.txt) |
| 实际交付 | 发布通道关闭后在独立消费通道同步执行 `basic.get`，库区分 `basic.get_empty` 与 `basic.get_ok`。A、B 都实际读空，C 对交付的消息校验 ID 和载荷后才发送消费 ACK，随后再次读取为空。Broker 最后确认 ready、unacknowledged 均为 0。[PHP 实现](../experiment.php) · [复位观测](auditor-01/after-reset.txt) |
| 环境隔离 | 就绪检查实际登录 `publisher-routing` 并打开 AMQP 通道。合并 Compose 配置只有一个 Broker 数据挂载，绑定到本题目录，两个端口均限定回环。实际容器用锁定镜像摘要、2 CPU、1 GiB；PHP 运行时加载 php-amqplib 3.7.5。01 实验及共享编排对照基线无差异。[环境检查](auditor-01/environment.txt) · [实例与版本](auditor-01/fresh.txt) |
| 结论边界 | 对本次未匹配路由，发布 ACK 与 Return 可出现于同一条消息。C 的匹配路由通过实际交付验证。文档将证据限定在单节点 AMQP 0-9-1 的发布确认和路由。故障恢复与重新投递有各自的验证范围。[实验说明](../README.md#原理分析) · [RabbitMQ 发布确认时机](https://www.rabbitmq.com/docs/confirms#when-will-published-messages-be-confirmed-by-the-broker) |

## 干净环境独立复跑

启动前项目容器、网络、卷、两处数据路径及端口均已核对。审核容器 `31fa17af9bcc` 与实施的 `5a9dff16884f3` 不同。两方各自复位前后实例 ID 一致，审核轮的复位在原容器中清除本题队列与交换机，核对空拓扑后重新播种。审核证据中仅整理行尾空白。[启动前检查](auditor-01/preflight.txt) · [独立首跑](auditor-01/fresh.txt) · [独立复位](auditor-01/after-reset.txt)

| 组别 | 四轮每轮实际发布回调 | 四轮每轮实际队列交付 |
| --- | --- | --- |
| A `order.unbound`，`mandatory=false` | ACK，序号 1 | 0 条 |
| B `order.unbound`，`mandatory=true` | Return 312 `NO_ROUTE`，序号 2，随后同 ID 的 ACK，序号 3 | 0 条 |
| C `order.ready`，`mandatory=true` | ACK，序号 4 | 1 条 `routable-001`，载荷 `order-001`，手动 ACK 后再次读空 |

按原始 JSON 逐条比对两个操作者的首跑和复位，四轮发布参数、回调 ID 与顺序、实际交付及消费 ACK 事件完全一致。合计发布 ACK 12 次、NACK 0 次、Return 4 次、实际交付 4 条。清理后容器、网络、卷、本题绑定目录及端口均无残留。[四轮比对](auditor-01/comparison.txt) · [清理记录](auditor-01/cleanup.txt)

## 检查命令与结果

- `php -l experiment.php`、`bash -n run.sh` 和 `composer check-platform-reqs` 通过。
- `composer validate --no-check-publish` 退出 0，提示已锁定的精确版本约束。
- `docker compose -f ../_env/compose.yaml -f compose.override.yaml -p lab-rabbitmq config --quiet` 退出 0，另核对合并配置 JSON 的项目、端口、vhost 和单一数据挂载。
- 实验目录执行 `./run.sh up`、`./run.sh seed`、`./run.sh run`、`./run.sh reset`、`./run.sh seed`、`./run.sh run`、`./run.sh down`，全部退出 0。四轮 JSON 原始输出比对通过。
- 根目录 `python3 -m unittest discover -s scripts -p 'test_*.py'` 通过 10 项。 `python3 scripts/lab.py --base 8515243` 校验通过，`git diff --exit-code 98a9a47 -- labs/rabbitmq/01-queue-types labs/rabbitmq/_env` 确认已有验收材料和基础编排无变化。
