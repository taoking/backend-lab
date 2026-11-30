# Redis 任务计划

[研究路线](README.md) · [面试索引](interview.md)

## 任务、验收与下一步

- Redis 01 固定背景 GET 请求速率，改变字符串值大小。优先建立客户端 RTT、发压调度延迟、Redis 命令计时的比对口径。已查方向和综合场景，当前仓库无重复题。
- 验收按[预注册设计](01-value-size-latency/design.md)。空实例与同实例复位后记录输入、有效负载、分位数、Redis 命令统计、实例标识及清理；同速率配对判定完成后，以证据解释是否观察到尾延迟变化。技术审查和新工作树空实例复跑需要独立操作者。
- 独立 Executor 已归档 800 与 400 请求/秒的空实例和同实例复位结果，已清理资源。两档复位轮均满足对照判据，两档空实例各有一个探针窗低于 99% 完成率。下一步交独立技术审查，再安排隔离复跑。
- 后续方向先评估热点的访问倾斜与值大小如何独立控制。淘汰、持久化和故障切换需要新的变量控制和资源安排。

## 实验事件

```lab-events
01-value-size-latency | PROPOSED | owner | coordinator | README.md
01-value-size-latency | DESIGNED | owner | coordinator | 01-value-size-latency/design.md
01-value-size-latency | IMPLEMENTED | executor | redis-executor-session | 01-value-size-latency/run.sh,01-value-size-latency/bench.py,_env/compose.yaml,01-value-size-latency/README.md
01-value-size-latency | EXECUTED | executor | redis-executor-session | 01-value-size-latency/results/executor-01/environment.txt,01-value-size-latency/results/executor-01/fresh-setup.txt,01-value-size-latency/results/executor-01/fresh-800.txt,01-value-size-latency/results/executor-01/reset-setup.txt,01-value-size-latency/results/executor-01/reset-800.txt,01-value-size-latency/results/executor-01/end-800.txt,01-value-size-latency/results/executor-01/cleanup.txt,01-value-size-latency/results/executor-02/environment.txt,01-value-size-latency/results/executor-02/fresh-setup.txt,01-value-size-latency/results/executor-02/fresh-400.txt,01-value-size-latency/results/executor-02/reset-setup.txt,01-value-size-latency/results/executor-02/reset-400.txt,01-value-size-latency/results/executor-02/end-400.txt,01-value-size-latency/results/executor-02/cleanup.txt,01-value-size-latency/README.md
01-value-size-latency | REVIEWED | reviewer | redis-review-session | 01-value-size-latency/results/review-01.md
01-value-size-latency | VERIFIED | verifier | redis-verifier-session | 01-value-size-latency/results/verifier-01/verification.md,01-value-size-latency/results/verifier-01/recomputed.txt,01-value-size-latency/results/verifier-01/800/environment.txt,01-value-size-latency/results/verifier-01/800/fresh-setup.txt,01-value-size-latency/results/verifier-01/800/fresh-run.txt,01-value-size-latency/results/verifier-01/800/reset-setup.txt,01-value-size-latency/results/verifier-01/800/reset-run.txt,01-value-size-latency/results/verifier-01/800/end.txt,01-value-size-latency/results/verifier-01/800/cleanup.txt,01-value-size-latency/results/verifier-01/400/environment.txt,01-value-size-latency/results/verifier-01/400/fresh-setup.txt,01-value-size-latency/results/verifier-01/400/fresh-run.txt,01-value-size-latency/results/verifier-01/400/reset-setup.txt,01-value-size-latency/results/verifier-01/400/reset-run.txt,01-value-size-latency/results/verifier-01/400/end.txt,01-value-size-latency/results/verifier-01/400/cleanup.txt
```

## 待协调

`lab-redis` 与 13479 仅在作者采样或独立复跑窗口使用，释放后检查容器、网络与监听。两次 Redis 采样串行，采样前检查宿主机已有负载，避开同机其他活跃压测。
