# 02 发布确认与路由退回实验设计

## 实验问题

PHP 发布者收到 Publisher Confirm 的 ACK 时，消息有无可能未进入任何队列？用户确认先做发布侧最小对照，使用 PHP CLI 和 php-amqplib。预期无法路由且开启 `mandatory` 时，同一条消息会先触发 `basic.return`，再收到发布 ACK。[RabbitMQ 发布确认时机](https://www.rabbitmq.com/docs/confirms#when-will-published-messages-be-confirmed-by-the-broker)

## 固定环境与输入

- 单节点 RabbitMQ 4.3.4，复用 [基础 Compose](../_env/compose.yaml) 现有镜像摘要、2 CPU、1 GiB 和回环端口 `13656`、`13672`。本题 Compose 覆盖文件只指定专用 vhost `publisher-routing` 和 Broker 数据目录 `../.lab-data/publisher-routing`（以基础 Compose 所在目录为相对路径基准）。项目名仍为 `lab-rabbitmq`，运行窗口独占该项目。基础 Compose 固定在 01 的验收指纹内。
- PHP 8.4 CLI，锁定 php-amqplib 3.7.5 和传递依赖。使用 AMQP 0-9-1。记录 PHP、客户端、Broker 精确版本、镜像摘要、资源上限和实例 ID。
- 持久化 direct 交换机 `lab02.orders` 只将路由键 `order.ready` 绑定到 durable Classic 队列 `lab02.target`。专用 vhost 无额外相关策略或其他测试绑定。三次发布使用持久化消息，串行等待每次确认终止。主对照使用相同消息 ID、载荷和路由键。

## 对照与预期

| 组别 | 路由键 | mandatory | 预期发布回调顺序 | 预期队列交付 |
| --- | --- | --- | --- | --- |
| A 基线 | `order.unbound` | false | ACK | 无 |
| B 对照 | `order.unbound` | true | Return（312 NO_ROUTE）→ ACK | 无 |
| C 正向校验 | `order.ready` | true | ACK | 同 ID、同载荷的 1 条 |

主对照唯一改变 `mandatory`。A 和 B 使用同一逻辑输入 ID `unroutable-001`，按组记录每次回调。正向校验使用 ID `routable-001`，验证绑定、PHP 收取路径和记录器。A、B、C 的 Publisher Confirm 始终开启。消费者手动 ACK 用于完成正向校验的队列交付。

## 采样与复跑

1. `up` 使用实验 PHP 客户端登录本题 vhost 并完成一次 AMQP 协议往返。`seed` 声明交换机、队列和唯一绑定，采集 Broker 拓扑，确认输入队列为空。每次发布前标明组、消息 ID、路由键和 mandatory 值。
2. 为真实 Confirm ACK、NACK、Return 回调记录递增序号、消息 ID、Return 回复码及路由信息。每组等待确认与退回的有限观测，消息按单次发布关联，回调序号来自客户端实际处理顺序。通过独立消费通道同步获取队列实际交付，采集空结果或交付 ID，校对正向载荷并 ACK，证实正向校验只有一条。
3. A、B 均 ACK，B 的 Return 在 ACK 前且匹配 312、消息 ID 和路由键，A、B 均未交付，C 确认并准确交付一次，即符合预测。有效观测相反则保留并分析。任一发布确认超时、连接异常、拓扑偏离或正向路径失败须显式退出，保留原始证据。
4. 空实例首跑后执行同实例 `reset → seed → run`。复位只删除本题拓扑和消息，同实例 ID 不变。两轮及独立实例复跑的回调顺序、ID 和交付计数应一致，耗时允许波动。`down` 清理本题绑定数据以及项目容器、网络和临时卷，并复查端口。

结论范围为 AMQP 0-9-1 的发布确认、路由与实际交付。消费进程崩溃、Broker 故障和持久化故障各需独立对照。
