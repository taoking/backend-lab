# 实施第三批采样口径优化说明

实施者 rabbitmq-04-executor 于 2026-12-03 启动新实例完成首跑（[fresh.txt](fresh.txt)），A/B/C 三组 200 条消息完整性校验全部通过，快慢分配与排空耗时高度符合预期：
- 组 A（`prefetch=0`）：快 `100` / 慢 `100`，排空 `10344.0 ms`（快消费者空等尾长 `9161.0 ms`）；
- 组 B（`prefetch=1`）：快 `178` / 慢 `22`，排空 `2293.9 ms`（快消费者空等尾长 `35.0 ms`）；
- 组 C（`prefetch=10`）：快 `172` / 慢 `28`，排空 `2888.7 ms`（快消费者空等尾长 `838.5 ms`）。

但本批同步暴露出 RabbitMQ 4.3.4 Quorum 队列的默认统计刷新机制：`rabbitmqctl environment` 显示 `collect_statistics_interval = 5000 ms`，Quorum 队列仅按 5 秒周期将 `messages_ready` 与 `messages_unacknowledged` 刷入 ETS 指标表供 `rabbitmqctl list_queues` 读取。因此：
- 组 A 直到第 4.48 s 才首次观测到非零 `unacked=60`（错过了突发瞬间 ~180–200 的真实峰值）；
- 组 B（2.29 s）与组 C（2.89 s）在首个 5 秒指标周期触发前就已排空完毕，导致 `list_queues` 全程采得 `ready=0, unacked=0`。

经实测验证（临时探针队列）：在不修改任何 Broker 配置的前提下，AMQP 协议原生 `queue.declare(passive=true)` 直接读取 Quorum 队列 Leader 的实时 `messages_ready` 与 `consumers`（零统计延迟），而 `rabbitmqctl list_channels` 直接向实时 `rabbit_channel` 进程查询各消费通道的 `messages_unacknowledged` 与 `prefetch_count`（同样零延迟且可区分单消费者在途数）。

优化方案：在保留 `rabbitmqctl list_queues` 作为开跑前（`pre-*`）与排空后（`post-*`）Broker 权威终态校验的基础上，排空采样循环改为组合采集实时 `queue.declare(passive=true)`（`ready` / `consumers`）与 `rabbitmqctl list_channels`（总计及单消费者通道 `unacked`），并在下一批 `executor-04` 从全新空实例完整完成首跑、复位重跑与清理核验。

[本批环境](environment.txt) · [本批原始输出](fresh.txt) · [清理核验](cleanup.txt)
