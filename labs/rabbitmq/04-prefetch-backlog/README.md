# RabbitMQ · 04 预取量（Prefetch）与积压排空

当队列突发积压且存在处理速度差异显著的快/慢消费者时，消费者端的 `basic.qos(prefetch)` 取值如何同时影响未确认消息（`Unacked`）堆积峰值、快慢消费者之间的任务分配比例以及整队积压排空耗时？本实验将每消费者通道的 `prefetch_count`（`global=false`）作为唯一自变量，设置三档对照（`0` / `1` / `10`）。[预注册设计](design.md)

## 环境配置

- **Broker 底座**：复用[共享 Compose](../_env/compose.yaml)锁定的 RabbitMQ 4.3.4 单节点镜像（`rabbitmq:4.3.4-management-alpine@sha256:09b39ca8a3e884e91cab8842cd41264de21aab0625e1f1d016a9a3135ba590ef`），2 CPU、1 GiB 内存，Compose 项目名 `lab-rabbitmq`，宿主机回环端口 `127.0.0.1:13656`（AMQP）与 `127.0.0.1:13672`（Management）。
- **本题增量覆盖**：通过[本题覆盖文件](compose.override.yaml)隔离 vhost `prefetch-backlog` 与临时持久化目录 `labs/rabbitmq/.lab-data/prefetch-backlog`，未触动共享底座。
- **客户端栈**：macOS arm64、Docker Engine 29.4.2、PHP 8.4.26 CLI（含 `sockets`、`mbstring`、`bcmath`、`json`、`pcntl`）、Composer 2.9.7、`php-amqplib 3.7.5`（AMQP 0-9-1）。[依赖配置](composer.json) · [依赖锁](composer.lock) · [运行环境](results/executor-04/environment.txt)
- **就绪探针**：`./run.sh up` 通过 PHP 客户端实际登录 `prefetch-backlog` vhost 完成 AMQP 0-9-1 通道握手后才返回就绪。

## 测试代码

- [运行入口脚本](run.sh) 统一编排五步生命周期（`up / seed / run / reset / down`），并在每组执行前核验单节点独占、无残留数据。
- [PHP 实验代码](experiment.php) 声明 durable direct 交换机 `lab04.work` 与三条独立的 durable Quorum 队列（`q_prefetch_0`、`q_prefetch_1`、`q_prefetch_10`）。
- **固定负载与消除竞态的时序**：
  1. 开跑前调用 `rabbitmqctl list_queues` 确认目标 Quorum 队列 `messages_ready == 0`、`messages_unacknowledged == 0`、`consumers == 0`。
  2. 为当前分组启动两个独立 PHP CLI 进程（各自独立 TCP 连接与通道，手动确认 `no_ack=false`，`basic_qos(0, prefetch, false)`）：
     - 快消费者（`fast`）：每条处理 `10 ms`（`usleep(10_000)`）后 `basic.ack`；
     - 慢消费者（`slow`）：每条处理 `100 ms`（`usleep(100_000)`）后 `basic.ack`。
  3. 通过 `rabbitmqctl list_queues` 确认目标队列 `consumers == 2` 后，由独立发布者进程开启 Publisher Confirm，一次性突发灌入 **200 条持久化消息**（`msg-0001`..`msg-0200`，每条精确 `1024 B` 载荷），校验全部 200 条收到 Broker Confirm ACK 且无 NACK/Return。
  4. 排空期间同步轮询采集 Broker 实时 `messages_ready`（AMQP `queue.declare(passive=true)`）与各消费者通道实时 `messages_unacknowledged`（`rabbitmqctl list_channels`），直至累计 ACK 达 200 且双计数归零；退出双消费者后等待 Quorum 队列完成指标刷新，再由 `rabbitmqctl list_queues` 执行终态归零核验，最后严格校验快/慢唯一消息 ID 集合互不相交且并集严格等于 200 条。

## 运行命令

从仓库根目录进入本题目录执行（期间独占 `lab-rabbitmq` 与 `13656/13672` 端口）：

```sh
cd labs/rabbitmq/04-prefetch-backlog
./run.sh up      # 安装依赖、启动 Broker 并执行真实 AMQP 握手探针
./run.sh seed    # 声明交换机与 3 条空 Quorum 队列并核验 Broker 拓扑
./run.sh run     # 串行执行组 A（prefetch=0）、组 B（prefetch=1）、组 C（prefetch=10）
./run.sh reset   # 删除队列与交换机，保留同一 Broker 容器实例
./run.sh seed    # 重建相同空拓扑
./run.sh run     # 同实例复位重跑，核对一致性
./run.sh down    # 移除容器、网络、卷与本题 .lab-data/prefetch-backlog
```

## 预期现象

| 组别 | `prefetch_count` | 预期 Broker `Unacked` 峰值 | 预期快/慢消费条数分配 | 预期排空总耗时趋势 |
| --- | ---: | --- | --- | --- |
| A（无流控基线） | `0`（不限） | 接近 `200`（双消费者各被轮询推送约 100 条） | 接近 `1:1`（各约 `100` 条），快消费者提前空等 | 最慢（约 `10 s`，被慢消费者囤积的约 100 条拖尾） |
| B（严格流控） | `1` | 总计 `<= 2`（单消费者 `<= 1`），剩余积压留在 Broker `Ready` | 明显向快消费者倾斜（约 `9:1`） | 最快（约 `2 s`，按处理能力公平分发） |
| C（适中窗口） | `10` | 总计 `<= 20`（单消费者 `<= 10`） | 明显向快消费者倾斜，慢消费者末尾最多多囤 `<= 10` 条 | 接近组 B 或略慢（约 `2–3 s`，远快于组 A） |

## 真实运行结果

2026-12-03，RabbitMQ 4.3.4、PHP 8.4.26、php-amqplib 3.7.5，同一容器实例 `94f0e28bf121...` 完成空实例首跑与复位重跑，两轮全部通过 200 条发布确认、唯一 ID 完整性（`overlap=0`、`union=200`、`missing=0`）及排空后 Broker `Ready=0 / Unacked=0 / Consumers=0` 核验。[运行环境](results/executor-04/environment.txt) · [首跑原始输出](results/executor-04/fresh.txt) · [复位重跑原始输出](results/executor-04/after-reset.txt)

| 组别（`prefetch`） | 轮次 | Broker `Ready` 峰值 | Broker `Unacked` 峰值（总 / 单通道） | 快 / 慢消费条数 | 快消费者空等尾长 | 整队排空总耗时 |
| --- | --- | ---: | --- | --- | ---: | ---: |
| A（`prefetch=0`） | 首跑 | `0` | `162`（单通道 `96`，首采 `[96, 66]`） | `100` / `100`（`50% / 50%`） | `9229.5 ms` | `10568.8 ms` |
| A（`prefetch=0`） | 复位重跑 | `0` | `159`（单通道 `96`，首采 `[96, 63]`） | `100` / `100`（`50% / 50%`） | `9248.9 ms` | `10513.3 ms` |
| B（`prefetch=1`） | 首跑 | `189` | `2`（单通道 `1`，全程 `[1, 1]`） | `176` / `24`（`88% / 12%`） | `60.1 ms` | `2542.9 ms` |
| B（`prefetch=1`） | 复位重跑 | `189` | `2`（单通道 `1`，全程 `[1, 1]`） | `176` / `24`（`88% / 12%`） | `82.3 ms` | `2538.5 ms` |
| C（`prefetch=10`） | 首跑 | `170` | `20`（单通道 `10`，稳态 `[10, 10]`） | `170` / `30`（`85% / 15%`） | `911.3 ms` | `3175.9 ms` |
| C（`prefetch=10`） | 复位重跑 | `170` | `20`（单通道 `10`，稳态 `[10, 10]`） | `170` / `30`（`85% / 15%`） | `955.7 ms` | `3189.6 ms` |

- **清理零残留**：正式批 `down` 后，核验 `lab-rabbitmq` 项目容器、网络、卷均为空，`.lab-data/prefetch-backlog` 目录已删除，`13656` 与 `13672` 端口无监听。[清理核验](results/executor-04/cleanup.txt)
- **前序调试批归档**：本实验前三个批次如实保留了工程踩坑现场与根因诊断：
  - `executor-01` 暴露 `run.sh` 采样循环在发布完成判断上的先查后判（TOCTOU）竞态；[诊断](results/executor-01/diagnosis.md)
  - `executor-02` 暴露 Quorum 队列在消费者关闭连接后 `list_queues` 指标异步归零的时序差；[诊断](results/executor-02/diagnosis.md)
  - `executor-03` 验证了 RabbitMQ 4.3.4 Quorum 队列默认 `collect_statistics_interval = 5000 ms` 导致 `rabbitmqctl list_queues` 对 `< 3 s` 的短排空全程返回 `0`，随后在 `executor-04` 改用零延迟的 AMQP `queue.declare(passive=true)` + `rabbitmqctl list_channels` 完整捕捉三组实时峰值曲线。[第三批原始输出](results/executor-03/fresh.txt) · [第三批诊断](results/executor-03/diagnosis.md)

## 原理分析

1. **为什么 `prefetch=0` 会把快消费者“饿死”并拖慢整队 4 倍？**
   在 AMQP 0-9-1 中，`basic.qos(prefetch=0)` 表示关闭在途未确认流控。200 条消息突发进入 Quorum 队列后，Broker 按轮询（Round-Robin）立即将约 100 条推给 `fast`、100 条推给 `slow`，消息迅速从 Broker `Ready` 转移到两个消费者的 TCP 接收缓冲区与 Broker `Unacked` 表中（首采即观测到 `ready=0`、`per_consumer=[96, 66]`）。快消费者仅用 `1.26–1.34 s` 就处理完自己的 100 条（第二次采样 `[91, 21]`，第三次 `[85, 0]`），之后便无消息可拉，只能空等超过 `9.2 s` 直到慢消费者逐条消化完自己囤积的 100 条，整队耗时被拉长至 `10.5 s`。[首跑组 A 采样](results/executor-04/fresh.txt)
2. **为什么 `prefetch=1` 能实现“能者多劳”并把排空压缩到 `2.54 s`？**
   设置 `prefetch=1, global=false` 后，Broker 为每个消费者通道严格维持最多 1 条未确认消息（两轮实测全程 `per_consumer=[1, 1]`、`unacked_peak=2`），其余 `189` 条积压安全留在 Broker `Ready` 中。快消费者每 `~12 ms`（`10 ms` 模拟耗时 + 调度与 ACK 往返）确认并拉取下一条，慢消费者每 `~105 ms` 确认一条，最终自然形成 `176:24`（`88% : 12%`）的按能力分配，快消费者末尾空等仅 `60–82 ms`，整队排空比组 A 快 **4.16 倍**。[首跑组 B 采样](results/executor-04/fresh.txt)
3. **`prefetch=10` 的窗口权衡：批量缓冲 vs 慢节点拖尾**
   当 `prefetch=10` 时，两通道稳态各保持 10 条在途（`unacked_peak=20`、`per_consumer_max=10`），`Ready` 峰值为 `170`。在队列主排空期，`fast` 仍承担了 `85%`（`170` 条），但当 `Ready` 在 `~2.25 s` 耗尽时，`slow` 手中仍囤积着最后近 `10` 条未确认消息（采样可见 `ready=0` 时 `per_consumer=[3, 0]` / `[4, 0]`），形成 `911–956 ms` 的慢尾，总耗时 `3.18–3.19 s`（比组 B 慢 `~0.64 s`，但仍比组 A 快 **3.3 倍**）。这精准印证了工程上选择 `prefetch` 的核心权衡：单条处理越重、快慢节点差异越大，过大的 `prefetch` 越容易造成尾部倾斜与消费者内存膨胀；而在高网络 RTT 或极轻量任务下，`prefetch=1` 每次等待 ACK 往返会限制单连接吞吐，需要适中窗口（如 `10–50`）摊薄 RTT。[首跑组 C 采样](results/executor-04/fresh.txt)
4. **意外收获：Quorum 队列监控的 5 秒统计延迟**
   在 `executor-03` 中，仅用 `rabbitmqctl list_queues` 对 Quorum 队列做 200 ms 采样时，组 A 直到 `4.48 s` 才首次看到 `unacked=60`，组 B（`2.29 s`）与组 C（`2.89 s`）甚至全程读到 `0`。这是因为 RabbitMQ 4.3.4 默认 `collect_statistics_interval = 5000 ms`，Quorum 队列按 5 秒周期才向 ETS 指标表刷写 `messages_ready` / `messages_unacknowledged`。排查瞬时突发积压或短时流控异常时，应结合 `rabbitmqctl list_channels`（直连通道进程获取实时 `messages_unacknowledged`）与 AMQP `queue.declare(passive=true)`（直读队列 Leader 实时 `messages_ready`），而不要把 `list_queues` 的 `0` 误判为“没有积压”。[第三批诊断](results/executor-03/diagnosis.md)
5. **适用边界与生产建议**
   本结论基于单节点 RabbitMQ 4.3.4 Quorum 队列、本机回环低 RTT、固定 1 KiB 载荷、PHP 单进程同步手动 ACK（每条 `10 ms` / `100 ms`）。生产环境若存在高网络 RTT（如跨机房）、大消息体或消费者 OOM 崩溃触发的大批量重投风险，需要结合单条耗时与 RTT 实测 `prefetch` 拐点，避免将 `prefetch` 保持默认的 `0`（无限预取）。

## 面试要点

- **一句话结论**：在 RabbitMQ 4.3.4 Quorum 队列中，关闭流控（`prefetch=0`）会导致 Broker 将突发积压按轮询提前囤给慢消费者（`100:100`、`Unacked` 峰值 `159–162`），快消费者提前空等 `9.2 s`、整队排空拖慢至 `10.5 s`；开启 `prefetch=1` 将总未确认锁在 `<= 2`（单通道 `<= 1`），分配自然收敛到 `176:24`，排空缩短至 `2.54 s`（提速 4.1 倍）。[首跑实测](results/executor-04/fresh.txt) · [复位重跑](results/executor-04/after-reset.txt)
- **追问 1：为什么生产上不建议无脑把所有队列都设成 `prefetch=1`？**
  `prefetch=1` 虽然消除了慢消费者拖尾（本题末尾空等仅 `60–82 ms`），但每条消息必须经历完整的“投递 → 处理 → ACK 回传 → 拉下一条”串行往返；当单条业务处理极快（例如 `< 1 ms`）或客户端与 Broker 之间网络 RTT 较高时，`prefetch=1` 会让消费者大部分时间花在网络等待上，此时应选择如 `10–50` 的适中窗口（本题 `prefetch=10` 保持了 `85%` 的快消费占比且仅引入约 `0.9 s` 尾差）。[组 B/C 对比](results/executor-04/fresh.txt)（高 RTT 下的具体吞吐拐点属理论待验证，需另设网络延迟对照实验。）
- **追问 2：消费者已经设置了 `prefetch=0` 且只有 1 个 PHP 进程在同步处理，为什么 Broker 的 `Unacked` 会飙升到上百？**
  `Unacked` 统计的是“Broker 已发往消费者 TCP 连接但尚未收到 `basic.ack` 的消息总数”，而非消费者应用代码此刻正在执行回调的条数。本题单进程 PHP 回调内并发始终为 `1`（`client_in_flight_peak=1`），但 `prefetch=0` 允许 Broker 把约 100 条消息一次性压入该消费者的客户端/内核 TCP 接收缓冲区，因此 Broker 侧单通道 `Unacked` 立即冲高至 `96`，一旦该进程崩溃，这近百条消息会瞬间全部重投。[首跑组 A 指标](results/executor-04/fresh.txt)
- **追问 3：排查 Quorum 队列瞬时积压时，为什么 `rabbitmqctl list_queues` 有时显示 `0` 但消费者其实正在狂跑？**
  RabbitMQ 4.3.4 默认 `collect_statistics_interval = 5000 ms`，Quorum 队列的 `list_queues` 指标按 5 秒周期异步刷入 ETS；短于 5 秒的突发排空（如本题组 B `2.29 s`、组 C `2.89 s`）在 `list_queues` 中可能完全呈现 `0`，排查实时在途未确认数应优先查看 `rabbitmqctl list_channels`。[第三批实测](results/executor-03/fresh.txt) · [第三批诊断](results/executor-03/diagnosis.md)
- **易错点**：把 `basic.qos` 的 `global=true` 与 `global=false` 混为一谈。在 RabbitMQ 中，`global=false` 才是“每个消费者独立生效的预取上限”（本题组 B 双消费者总 `Unacked <= 2`、组 C `<= 20`）；而 `global=true` 是作用于整个 Channel 上所有消费者共享的上限，且 Quorum 队列不支持 `global=true`。[RabbitMQ 消费者预取文档](https://www.rabbitmq.com/docs/consumer-prefetch)

## 独立交接

各阶段实施取证、独立审核复跑与最终验收签收入口统一登记在[方向计划](../plan.md)，按[验收门禁](../../../governance/workflow.md)核验。
