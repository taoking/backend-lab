# Redis 任务计划

[研究路线](README.md) · [面试索引](interview.md)

## 任务、验收与下一步

- Redis 01 固定背景 GET 请求速率，改变字符串值大小。优先建立客户端 RTT、发压调度延迟、Redis 命令计时的比对口径。已查方向和综合场景，当前仓库无重复题。
- 验收按[预注册设计](01-value-size-latency/design.md)。空实例与同实例复位后记录输入、有效负载、分位数、Redis 命令统计、实例标识及清理；同速率配对判定完成后，以证据解释是否观察到尾延迟变化。技术审查和新工作树空实例复跑需要独立操作者。
- Redis 01 已验收。400 档在独立环境的空实例和复位两批共四个有效配对全部达到门槛。800 档独立复跑有三组有效配对达标，复位批有一组因探针完成率不足无效。作者两档的初始批各有一个无效窗口，结论范围见[验收记录](01-value-size-latency/results/acceptance.md)。
- Redis 02 已确认用 Python 与模拟回源比较 LRU 和 LFU。三种访问模式、固定资源预算、有效性判据与复跑口径见[预注册设计](02-eviction-policy/design.md)。
- Redis 02 已验收。完整作者补跑和独立复跑共 12 组策略配对、24 个实验臂，全部有效。[验收](02-eviction-policy/results/acceptance.md)
- Redis 03 已确认以 Python 验证 Fork 数据规模、COW 写入范围和 RDB/AOF 重启恢复。[预注册设计](03-persistence-cow/design.md)
- Redis 03 第四批完整完成空实例首跑和复位重跑，确认无其他项目容器启动。两轮共 24 次自然 Fork、8 个 COW 臂和 4 次恢复断言通过，待独立复跑审核。[实验结果](03-persistence-cow/README.md#真实运行结果)
- 热键分片倾斜、TTL 和故障切换保留为后续候选。

## 实验事件

```lab-events
01-value-size-latency | PROPOSED | owner | coordinator | README.md
01-value-size-latency | DESIGNED | owner | coordinator | 01-value-size-latency/design.md
01-value-size-latency | IMPLEMENTED | executor | redis-executor-session | 01-value-size-latency/run.sh,01-value-size-latency/bench.py,_env/compose.yaml,01-value-size-latency/README.md
01-value-size-latency | EXECUTED | executor | redis-executor-session | 01-value-size-latency/results/executor-01/environment.txt,01-value-size-latency/results/executor-01/fresh-setup.txt,01-value-size-latency/results/executor-01/fresh-800.txt,01-value-size-latency/results/executor-01/reset-setup.txt,01-value-size-latency/results/executor-01/reset-800.txt,01-value-size-latency/results/executor-01/end-800.txt,01-value-size-latency/results/executor-01/cleanup.txt,01-value-size-latency/results/executor-02/environment.txt,01-value-size-latency/results/executor-02/fresh-setup.txt,01-value-size-latency/results/executor-02/fresh-400.txt,01-value-size-latency/results/executor-02/reset-setup.txt,01-value-size-latency/results/executor-02/reset-400.txt,01-value-size-latency/results/executor-02/end-400.txt,01-value-size-latency/results/executor-02/cleanup.txt,01-value-size-latency/README.md
01-value-size-latency | REVIEWED | reviewer | redis-review-session | 01-value-size-latency/results/review-01.md
01-value-size-latency | VERIFIED | verifier | redis-verifier-session | 01-value-size-latency/results/verifier-01/verification.md,01-value-size-latency/results/verifier-01/recomputed.txt,01-value-size-latency/results/verifier-01/800/environment.txt,01-value-size-latency/results/verifier-01/800/fresh-setup.txt,01-value-size-latency/results/verifier-01/800/fresh-run.txt,01-value-size-latency/results/verifier-01/800/reset-setup.txt,01-value-size-latency/results/verifier-01/800/reset-run.txt,01-value-size-latency/results/verifier-01/800/end.txt,01-value-size-latency/results/verifier-01/800/cleanup.txt,01-value-size-latency/results/verifier-01/400/environment.txt,01-value-size-latency/results/verifier-01/400/fresh-setup.txt,01-value-size-latency/results/verifier-01/400/fresh-run.txt,01-value-size-latency/results/verifier-01/400/reset-setup.txt,01-value-size-latency/results/verifier-01/400/reset-run.txt,01-value-size-latency/results/verifier-01/400/end.txt,01-value-size-latency/results/verifier-01/400/cleanup.txt
01-value-size-latency | ACCEPTED | director | coordinator | 01-value-size-latency/results/acceptance.md
02-eviction-policy | PROPOSED | owner | redis-02-owner | README.md
02-eviction-policy | CONFIRMED | owner | redis-02-owner | 02-eviction-policy/design.md
02-eviction-policy | EXECUTED | executor | redis-02-executor | 02-eviction-policy/run.sh,02-eviction-policy/bench.py,02-eviction-policy/compose.yaml,02-eviction-policy/README.md,02-eviction-policy/results/executor-01/environment.txt,02-eviction-policy/results/executor-01/fresh.txt,02-eviction-policy/results/executor-01/after-reset.txt,02-eviction-policy/results/executor-01/cleanup.txt
02-eviction-policy | FAILED | coordinator | redis-02-coordinator | 02-eviction-policy/results/coordination-01.md
02-eviction-policy | EXECUTED | executor | redis-02-executor | 02-eviction-policy/run.sh,02-eviction-policy/bench.py,02-eviction-policy/compose.yaml,02-eviction-policy/README.md,02-eviction-policy/results/executor-03/environment.txt,02-eviction-policy/results/executor-03/fresh.txt,02-eviction-policy/results/executor-03/after-reset.txt,02-eviction-policy/results/executor-03/docker-events.txt,02-eviction-policy/results/executor-03/docker-event-replay.txt,02-eviction-policy/results/executor-03/docker-ps.txt,02-eviction-policy/results/executor-03/cleanup.txt
02-eviction-policy | AUDITED | auditor | redis-02-auditor | 02-eviction-policy/results/audit-01.md,02-eviction-policy/results/auditor-01/environment.txt,02-eviction-policy/results/auditor-01/fresh.txt,02-eviction-policy/results/auditor-01/after-reset.txt,02-eviction-policy/results/auditor-01/cleanup.txt,02-eviction-policy/results/auditor-01/host-load.txt,02-eviction-policy/results/auditor-01/verification.txt
02-eviction-policy | ACCEPTED | coordinator | redis-02-coordinator | 02-eviction-policy/results/acceptance.md
03-persistence-cow | PROPOSED | owner | redis-03-owner | README.md
03-persistence-cow | CONFIRMED | owner | redis-03-owner | 03-persistence-cow/design.md
03-persistence-cow | FAILED | executor | redis-03-executor | 03-persistence-cow/results/executor-01/diagnosis.md,03-persistence-cow/results/executor-01/fresh.txt,03-persistence-cow/results/executor-01/environment.txt,03-persistence-cow/results/executor-01/cleanup.txt
03-persistence-cow | EXECUTED | executor | redis-03-executor | 03-persistence-cow/run.sh,03-persistence-cow/bench.py,03-persistence-cow/compose.yaml,03-persistence-cow/sample-memory.sh,03-persistence-cow/README.md,03-persistence-cow/results/executor-04/environment.txt,03-persistence-cow/results/executor-04/fresh.txt,03-persistence-cow/results/executor-04/after-reset.txt,03-persistence-cow/results/executor-04/verification.txt,03-persistence-cow/results/executor-04/redis-server.txt,03-persistence-cow/results/executor-04/docker-events.txt,03-persistence-cow/results/executor-04/docker-ps.txt,03-persistence-cow/results/executor-04/docker-event-replay.txt,03-persistence-cow/results/executor-04/cleanup.txt
03-persistence-cow | AUDITED | auditor | redis-03-auditor | 03-persistence-cow/results/audit-05.md,03-persistence-cow/results/auditor-05/environment.txt,03-persistence-cow/results/auditor-05/fresh.txt,03-persistence-cow/results/auditor-05/after-reset.txt,03-persistence-cow/results/auditor-05/verification.txt,03-persistence-cow/results/auditor-05/redis-server.txt,03-persistence-cow/results/auditor-05/docker-events.txt,03-persistence-cow/results/auditor-05/docker-event-replay.txt,03-persistence-cow/results/auditor-05/docker-ps.txt,03-persistence-cow/results/auditor-05/preflight-wait.txt,03-persistence-cow/results/auditor-05/background-stats.txt,03-persistence-cow/results/auditor-05/cleanup.txt
```

## 待协调

Redis 02 第一批的复位轮有 MySQL 容器重叠，第二批只归档首轮。两批历史证据均保留。正式结果采用第三批和独立审核批次，项目及端口已释放。

Redis 03 的正式作者结果保留为 `EXECUTED`。四次独立审核尝试已归档，包含外部 Docker 任务重叠和一次 3,920/4,000 的窗内写入，低于预注册的 99% 门槛。审核资源、两端口和专用数据目录均已释放。继续审核需约七分钟无其他 Docker 测试干扰的窗口，再从空实例跑首轮与复位。 [作者核验](03-persistence-cow/results/executor-04/verification.txt) · [窗内漏发](03-persistence-cow/results/auditor-02/diagnosis.md) · [最近一次重叠和清理](03-persistence-cow/results/auditor-04/diagnosis.md)
