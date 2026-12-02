# 实施第二批取证中断

实施者 rabbitmq-04-executor 于 2026-12-03 启动新实例复跑。组 A 200 条消息全部完成发布、消费与 ACK，双消费者按停止信号关闭 AMQP 连接后，`run.sh` 立即调用 `check_topology post-A`。在 RabbitMQ 4.3.4 Quorum 队列中，消费者取消/断连后的 `consumers` 计数经由 `ra` 异步更新，导致断连后数毫秒内的即时 `list_queues` 尚未归零，`post-A` 校验误报退出；数秒后复查确认 `q_prefetch_0` 的 `messages_ready=0, messages_unacknowledged=0, consumers=0`。

修复方案：
1. 在 `run.sh` 等待双消费者进程退出后，轮询 `rabbitmqctl list_queues` 等待 `consumers == 0 && ready == 0 && unacked == 0`（上限 5 秒）再执行 `post-<group>` 终态校验；
2. 在 `experiment.php` 的 `assertEmptyQuorumQueue` 异常信息中输出队列实时字段，便于排查。

本批已执行 `down` 并核验零残留，下一批 `executor-03` 从全新空实例完整复跑。

[本批环境](environment.txt) · [本批原始输出](fresh.txt) · [清理核验](cleanup.txt)
