# 实施首批取证中断

实施者 rabbitmq-04-executor 于 2026-12-03 启动新实例。AMQP 探针、`seed` 与组 A `pre-A` 检查均通过，双消费者就绪并启动突发发布。但 `run.sh` 采样循环存在先查后判（TOCTOU）竞态：首轮 `rabbitmqctl list_queues` 在发布者建连前取到 `ready=0, unacked=0`，而该条 `docker compose exec` 返回宿主机时发布者已写完 `pub.done`，导致循环误判排空完成并提前终止双消费者（此时 `q_prefetch_0` 实际残留 158 条未确认消息被重新入队，`post-A` 校验拦截退出）。

修复方案：在发起每次 Broker 采样前检查 `pub.done` 状态，同时让快/慢消费者各自递增轻量 ACK 计数日志，采样循环仅在“采样前发布已确认完毕 + 消费者累计 ACK 达 200 条 + Broker `messages_ready == 0` 且 `messages_unacknowledged == 0`”三项同时满足时才结束。本批已执行 `down` 并核验零残留，下一批 `executor-02` 从全新空实例完整复跑。

[首批环境](environment.txt) · [首批原始输出](fresh.txt) · [清理核验](cleanup.txt)
