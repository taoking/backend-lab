# Redis 面试索引

| 问题 | 证据入口 | 验证进度 |
| --- | --- | --- |
| `GET` 的 O(1) 为什么不能预测大响应的端到端延迟？ | [01 面试要点](01-value-size-latency/README.md#面试要点) | 已验收。键查询与响应构造、传输分别观察 |
| 小请求的客户端 P99 上升时，怎样对照 Redis 命令计时？ | [独立复跑数据](01-value-size-latency/results/verifier-01/verification.md#计数复核和范围) | 已验收。探针 RTT、发压调度、服务端命令计时和输出字节分别观察 |
| 怎样区分大键、热键与热点分片？ | [方向路线](README.md) | 理论待验证 |
| 稳定热点、一次性扫描与热点切换分别怎样影响 LRU 和 LFU 的取舍？ | [02 实测与独立审核](02-eviction-policy/results/audit-01.md) | 已验收。对照缓存命中、回源与恢复曲线 |
| 命中率提高后，应用 P99 和失败率会怎样变化？ | [02 面试要点](02-eviction-policy/README.md#面试要点) | 已验收。稳定热点和回源拥塞的结果不同 |
| RDB 快照和 AOF 重写时，怎样区分 Fork 暂停、后台耗时与客户端尾延迟？ | [03 自然 Fork](03-persistence-cow/README.md#自然-fork) | 已验收。分别对照单次 Fork 和探针窗口 |
| 为什么相同写量会造成不同的 COW，怎样读取容器内存？ | [03 写时复制](03-persistence-cow/README.md#写时复制) | 已验收。对照目标键覆盖范围和匿名内存、文件缓存 |
| RDB 与 AOF 重启各能恢复哪个时点的写入？ | [03 重启恢复](03-persistence-cow/README.md#重启恢复) | 已验收。以 Fork 前后标记和 AOF 刷盘应答核对 |
| 旧主 `SET OK` 后为什么仍可能丢写入？`WAIT` 对应用确认有什么影响？ | [06 面试要点](06-sentinel-failover/README.md#面试要点) · [独立复算](06-sentinel-failover/results/auditor-01/verification.txt) | 已验收。按同连接读应答、复制偏移、晋升身份和新主键值核对 |
| 大量缓存键同时到期时，为什么命中率和总回源量不足以描述风险？ | [04 独立审核](04-ttl-jitter/results/audit-01.md) | 已验收。结合逐秒回源峰值、排队、失败和成功延迟 |
| RDB 保存时，零业务写入还有多少 COW？等量写入覆盖不同会怎样？ | [05 独立复跑](05-rdb-cow-thp/results/audit-01.md#独立复跑) | 已验收。四轮零写入约 1.4 MiB，等量分散写比集中写多约 15.4 MiB |
| 怎样确认 Redis 的 THP 对照生效，并解读 COW 变化？ | [05 大页证据与边界](05-rdb-cow-thp/results/audit-01.md#教学有效性l2) | 已验收。核对进程标记与实际大页，区分整次保存的估计峰值和写入窗内采样 |
