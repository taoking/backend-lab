# 实施批次 01 诊断

2026-12-02，操作者 rabbitmq-01-executor。

三种队列均确认了 100 条发布。Classic 首次消费并 ACK 100 条，Broker 为 ready=0、unacknowledged=0，第二次订阅在观察窗口内收到 0 条。Quorum 的 A 同样收到并 ACK 100 条，协议关闭完成后的第一条 Broker 采样仍为 ready=100、unacknowledged=0，脚本用单次采样触发了失败。Quorum 的 B 与 Stream 的消费阶段尚未执行。[首跑](fresh.txt)

同一容器稍后再次查询，Quorum 的计数已经为 0/0。两次观测的差异说明第一次采样还没有反映最终状态，这批日志无法区分 Broker 内部处理与统计更新的各自延迟。[复查](diagnostic.txt)

恢复方案是记录 Classic 和 Quorum 的每次实际采样，最多 10 次，相邻失败采样间等待 1 秒，单次 Broker 命令超时为 5 秒。在观察到 0/0 之后才启动 B。改动只针对计数取样，保持原实验判据和观测顺序。批次 01 的容器、网络、临时数据和监听端口已清理。[清理](cleanup.txt)
