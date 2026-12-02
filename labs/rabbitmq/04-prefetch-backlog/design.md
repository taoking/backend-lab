# 04 预取量（Prefetch）与积压排空实验设计

## 实验问题与用户确认范围

当队列突发积压且存在处理速度差异显著的快/慢消费者时，消费者端的 `basic.qos(prefetch)` 取值如何同时影响未确认消息（`Unacked`）堆积峰值、快慢消费者之间的任务分配比例以及整队积压排空耗时？

用户已确认采用 **快/慢双消费者三档对照（`prefetch=0` vs `prefetch=1` vs `prefetch=10`）**，沿用 **PHP 8.4 CLI + `php-amqplib 3.7.5`** 与 RabbitMQ 4.3.4 **Quorum 队列**。

## 固定环境与输入

- **共享底座复用与隔离**：复用 [基础 Compose](../_env/compose.yaml) 锁定的 RabbitMQ 4.3.4 镜像摘要、单节点 2 CPU、1 GiB、`lab-rabbitmq` 项目名及回环端口 `127.0.0.1:13656`、`127.0.0.1:13672`（不修改共享 `_env/compose.yaml`）。通过本题 `compose.override.yaml` 单独指定 vhost `prefetch-backlog` 与宿主机临时数据目录 `labs/rabbitmq/.lab-data/prefetch-backlog`。
- **客户端栈**：PHP 8.4 CLI + `php-amqplib 3.7.5`（AMQP 0-9-1）。运行时如实打印精确 PHP 版本、扩展、客户端版本、Broker 版本与容器镜像摘要，不对小补丁号做硬编码阻断。
- **拓扑与突发负载**：
  - 每组使用独立的 durable Quorum 队列（`q_prefetch_0`、`q_prefetch_1`、`q_prefetch_10`，绑定同一 direct 交换机，开跑前确认队列为空且 `consumers == 0`）。
  - 负载固定为 **200 条持久化消息**（每条载荷 1 KiB，含唯一消息 ID `msg-0001`..`msg-0200`），发布端开启 Publisher Confirm，确认 200 条全部收到 Broker ACK。
- **消除启动竞态的固定时序**：
  1. 先为当前分组启动 **2 个独立的 PHP CLI 消费者进程**（各自独立 TCP 连接与通道，手动确认 `no_ack=false`，`basic.qos(0, N, false)` 按每消费者通道生效）：
     - **快消费者（`fast`）**：收到消息后固定处理 `10 ms`（`usleep(10000)`），随后发送 `basic.ack`。
     - **慢消费者（`slow`）**：收到消息后固定处理 `100 ms`（`usleep(100000)`），随后发送 `basic.ack`。
  2. 通过 Broker 侧 `rabbitmqctl list_queues` 确认目标队列 `consumers == 2` 后，再由独立发布者进程一次性突发灌入 200 条持久化消息（记录发布起止耗时与 Confirm 计数），避免因进程启动快慢差异导致 `prefetch=0` 组被单个消费者独吞全部消息。
  3. 同步启动轮询采样器（每 `200 ms` 查询一次 `rabbitmqctl list_queues`）采集排空过程中的 `messages_ready`、`messages_unacknowledged` 与 `consumers` 序列，直至 200 条全部被 ACK 且 Broker 侧双计数归零。

## 控制变量与事前预期

唯一自变量为每消费者 `basic.qos` 的 `prefetch_count`（`global=false`）：

| 组别 | `prefetch_count` | 预期未确认峰值（Broker / 客户端在途） | 预期快/慢消费条数分配 | 预期整队排空总耗时趋势 |
| --- | ---: | --- | --- | --- |
| A（无流控基线） | `0`（不限） | 接近 `200`（双消费者各自被轮询推送约 100 条） | 接近 `1:1`（各约 `100` 条），快消费者提前空等 | 最慢（约 `10 s`，被慢消费者囤积的约 100 条拖尾） |
| B（严格流控） | `1` | 总计 `<= 2`（每消费者 `<= 1`），剩余积压留在 Broker `Ready` 中 | 明显向快消费者倾斜（约 `9:1`，快约 `180` 条、慢约 `20` 条） | 最快（约 `2 s`，实现按处理能力公平分发） |
| C（适中窗口） | `10` | 总计 `<= 20`（每消费者 `<= 10`） | 仍明显向快消费者倾斜（慢消费者末尾最多多囤 `<= 10` 条） | 接近组 B 或略慢（约 `2–3 s`，远快于组 A） |

**可证伪判据**：若在有效拓扑与同步就绪前提下，组 B 观测到单消费者在途未确认 > 1 或总未确认 > 2、组 C 观测到总未确认 > 20，或组 A 未显著慢于组 B 且未出现大额未确认堆积，须如实保存证据并补充协议/日志诊断。[RabbitMQ 消费者预取](https://www.rabbitmq.com/docs/consumer-prefetch) · [Quorum 队列文档](https://www.rabbitmq.com/docs/quorum-queues)

## 取证、复跑与适用边界

1. **统一五步入口**：在 `labs/rabbitmq/04-prefetch-backlog/run.sh` 提供 `up / seed / run / reset / down`：
   - `up`：校验 `lab-rabbitmq` 未被其他数据目录占用，安装 Composer 依赖，拉起容器并用真实 AMQP 客户端探针确认 vhost `prefetch-backlog` 就绪。
   - `seed`：声明并校验交换机与 3 条空 Quorum 队列，写入本轮固定输入参数。
   - `run`：串行执行组 A（`prefetch=0`）、组 B（`prefetch=1`）、组 C（`prefetch=10`），记录每组发布 Confirm 数、双消费者各自确认条数与唯一 ID 集合完整性（并集严格 200 条、交集为空）、消费过程 `Ready` / `Unacked` 峰值轨迹以及排空耗时。
   - `reset`：在保留同一容器实例的前提下，清空并重建实验队列与临时输出，核验容器 ID 不变。
   - `down`：停止并移除 `lab-rabbitmq` 容器、网络与本题 `.lab-data/prefetch-backlog`，验证端口 `13656/13672` 释放。
2. **复跑一致性口径**：
   - **必须严格一致**：发布确认 200 条、每组快慢确认 ID 并集 200 且无重复/无丢失、组 B `Unacked <= 2`、组 C `Unacked <= 20`、排空结束后 Broker 侧 `Ready == 0` 且 `Unacked == 0`、组 A 明显慢于组 B 且 `Unacked` 峰值远高于组 B。
   - **允许合理漂移**：快/慢消费条数精确值（受 OS 调度与 `usleep` 精度影响允许数条波动）、各组排空毫秒数、Broker 200 ms 采样瞬时峰值。
3. **适用边界**：结论限定于 RabbitMQ 4.3.4 单节点 Quorum 队列、AMQP 0-9-1、纯手工 ACK、固定 1 KiB 载荷与确定性耗时模拟；网络高 RTT 场景下 `prefetch=1` 因往返延迟导致的吞吐下降，以及消费者 OOM 崩溃触发的大批量重投需另设对照验证。
