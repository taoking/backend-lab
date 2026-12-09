# Redis 任务计划

[研究路线](README.md) · [面试索引](interview.md)

## 任务、验收与下一步

- Redis 01 固定背景 GET 请求速率，改变字符串值大小。优先建立客户端 RTT、发压调度延迟、Redis 命令计时的比对口径。已查方向和综合场景，当前仓库无重复题。
- 验收按[预注册设计](01-value-size-latency/design.md)。空实例与同实例复位后记录输入、有效负载、分位数、Redis 命令统计、实例标识及清理；同速率配对判定完成后，以证据解释是否观察到尾延迟变化。技术审查和新工作树空实例复跑需要独立操作者。
- Redis 01 已验收。400 档在独立环境的空实例和复位两批共四个有效配对全部达到门槛。800 档独立复跑有三组有效配对达标，复位批有一组因探针完成率不足无效。作者两档的初始批各有一个无效窗口，结论范围见[验收记录](01-value-size-latency/results/acceptance.md)。
- Redis 02 已确认用 Python 与模拟回源比较 LRU 和 LFU。三种访问模式、固定资源预算、有效性判据与复跑口径见[预注册设计](02-eviction-policy/design.md)。
- Redis 02 已验收。完整作者补跑和独立复跑共 12 组策略配对、24 个实验臂，全部有效。[验收](02-eviction-policy/results/acceptance.md)
- Redis 04 已通过独立首轮、复位和最终验收。使用回环端口 13481，已观察到与 RabbitMQ 13656/13672 并行运行。试验结果与采样条件见[独立审核](04-ttl-jitter/results/audit-01.md)和[验收书](04-ttl-jitter/results/acceptance.md)。
- Redis 04 作者首跑与反序复位均完成。两轮同时到期与打散到期的回源峰值均为 500 与 92 次/秒，打散组两轮零失败。Redis 与 RabbitMQ 的端口并存已取证，Redis 资源已释放。[现场重算](04-ttl-jitter/results/executor-01/verification.txt)
- Redis 03 已验收。正式作者批次及独立第五批共验证 48 次自然 Fork、16 个 COW 条件和 8 次重启恢复。[审核](03-persistence-cow/results/audit-05.md) · [验收](03-persistence-cow/results/acceptance.md)
- Redis 05 已验收。实施与独立审核各完成正序和反序复位，共 20 个有效 RDB 窗口。四轮分散写比集中写多约 15.4 MiB COW。THP 允许臂的整次保存 COW 估计峰值高 64–188 KiB，2 秒窗内采样峰值的差异方向未一致复现。项目和端口已释放。[预注册设计](05-rdb-cow-thp/design.md) · [独立审核](05-rdb-cow-thp/results/audit-01.md) · [验收](05-rdb-cow-thp/results/acceptance.md)
- Redis 06 已验收。用户确认完整对照，客户端仅由 Python 改为 PHP。两轮实施和一轮独立复跑共 12 臂，复制通畅六臂均保留目标键，阻断六臂均缺失，`WAIT` 分别返回 1 和 0。两个无效实施批次保留，项目资源已释放。[预注册设计](06-sentinel-failover/design.md) · [审核](06-sentinel-failover/results/audit-01.md) · [验收](06-sentinel-failover/results/acceptance.md)
- 热键与分片倾斜仍为后续候选。

## 复制与故障切换路线

| 顺序 | 实验 | 需要回答的问题与证据 |
| --- | --- | --- |
| 1 | [Redis 06 · Sentinel 切换与写入确认](06-sentinel-failover/README.md)（L2，已验收） | 主节点确认写入后发生故障，切换后为何有的键能读到、有的丢失？对齐客户端应答、复制偏移与副本读值、Sentinel 切换事件和新主首次读写。 |
| 2 | 复制积压与 `PSYNC`（L2，后续候选） | 同样是副本恢复，何时能补发增量、何时要重新传快照？固定主从及写入轨迹，改变 backlog 能否覆盖缺口，核对 `PSYNC`、backlog 区间及全量、部分同步计数。 |
| 3 | Sentinel 的故障判断与切换授权（L2，后续候选） | 为什么已有 Sentinel 判断主节点下线，仍可能没有完成切换？固定三节点 Sentinel 编制和 quorum，改变可用 Sentinel 数，核对 `CKQUORUM`、主观/客观下线事件、选举和晋升。 |

- 首题使用一主一从、三个 Sentinel（quorum 2）、Redis 7.4.7 与 PHP。保持同一写入和故障流程，分别在复制通畅和仅复制链路阻断时，对照客户端以 `SET` 成功为准或要求同连接 `WAIT 1 500` 返回至少 1。所有组由独立控制流程在固定窗口终止旧主，通过 Sentinel 发现新主并逐键核对数据，分别记录命令应答、切主和恢复读写。
- 采样先核对共同基线已复制，再记录干预起止、目标写入前后的复制偏移、副本直接读值、Sentinel 下线及切主事件、`ROLE` 与新主读写。预期在有效阻断组看到旧主返回 `OK` 但目标键缺失，同时 `WAIT` 返回 0。通畅且 `WAIT` 返回 1 时，若同一副本成功晋升但目标键缺失，则推翻本拓扑内的预期。干预未生效、连接身份错配或切换未得到证实时，保留原始输出并判为证据不足。[Redis 复制](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/) · [Sentinel](https://redis.io/docs/latest/operate/oss_and_stack/management/sentinel/) · [WAIT](https://redis.io/docs/latest/commands/wait/)
- 分支 `lab/redis-06-sentinel-failover`。实施和独立审核分别由空白子会话承担。实验使用 `lab-redis` 项目私网，无宿主端口。耗时作为现场诊断记录。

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
04-ttl-jitter | PROPOSED | owner | redis-04-owner | README.md
04-ttl-jitter | CONFIRMED | owner | redis-04-owner | 04-ttl-jitter/design.md
04-ttl-jitter | EXECUTED | executor | redis-04-executor | 04-ttl-jitter/run.sh,04-ttl-jitter/ttl_bench.py,04-ttl-jitter/compose.yaml,04-ttl-jitter/README.md,04-ttl-jitter/results/executor-01/environment.txt,04-ttl-jitter/results/executor-01/fresh.txt,04-ttl-jitter/results/executor-01/after-reset.txt,04-ttl-jitter/results/executor-01/cleanup.txt,04-ttl-jitter/results/executor-01/docker-ps.txt,04-ttl-jitter/results/executor-01/docker-events.txt,04-ttl-jitter/results/executor-01/docker-event-replay.txt,04-ttl-jitter/results/executor-01/verification.txt
04-ttl-jitter | AUDITED | auditor | redis-04-auditor | 04-ttl-jitter/results/audit-01.md,04-ttl-jitter/results/auditor-01/environment.txt,04-ttl-jitter/results/auditor-01/compose-config.txt,04-ttl-jitter/results/auditor-01/preflight.txt,04-ttl-jitter/results/auditor-01/fresh.txt,04-ttl-jitter/results/auditor-01/after-reset.txt,04-ttl-jitter/results/auditor-01/docker-ps.txt,04-ttl-jitter/results/auditor-01/docker-events-recovered.txt,04-ttl-jitter/results/auditor-01/docker-event-replay-recovered.txt,04-ttl-jitter/results/auditor-01/cleanup.txt,04-ttl-jitter/results/auditor-01/verification.txt
04-ttl-jitter | ACCEPTED | coordinator | redis-04-coordinator | 04-ttl-jitter/results/acceptance.md
03-persistence-cow | PROPOSED | owner | redis-03-owner | README.md
03-persistence-cow | CONFIRMED | owner | redis-03-owner | 03-persistence-cow/design.md
03-persistence-cow | FAILED | executor | redis-03-executor | 03-persistence-cow/results/executor-01/diagnosis.md,03-persistence-cow/results/executor-01/fresh.txt,03-persistence-cow/results/executor-01/environment.txt,03-persistence-cow/results/executor-01/cleanup.txt
03-persistence-cow | EXECUTED | executor | redis-03-executor | 03-persistence-cow/run.sh,03-persistence-cow/bench.py,03-persistence-cow/compose.yaml,03-persistence-cow/sample-memory.sh,03-persistence-cow/README.md,03-persistence-cow/results/executor-04/environment.txt,03-persistence-cow/results/executor-04/fresh.txt,03-persistence-cow/results/executor-04/after-reset.txt,03-persistence-cow/results/executor-04/verification.txt,03-persistence-cow/results/executor-04/redis-server.txt,03-persistence-cow/results/executor-04/docker-events.txt,03-persistence-cow/results/executor-04/docker-ps.txt,03-persistence-cow/results/executor-04/docker-event-replay.txt,03-persistence-cow/results/executor-04/cleanup.txt
03-persistence-cow | AUDITED | auditor | redis-03-auditor | 03-persistence-cow/results/audit-05.md,03-persistence-cow/results/auditor-05/environment.txt,03-persistence-cow/results/auditor-05/fresh.txt,03-persistence-cow/results/auditor-05/after-reset.txt,03-persistence-cow/results/auditor-05/verification.txt,03-persistence-cow/results/auditor-05/redis-server.txt,03-persistence-cow/results/auditor-05/docker-events.txt,03-persistence-cow/results/auditor-05/docker-event-replay.txt,03-persistence-cow/results/auditor-05/docker-ps.txt,03-persistence-cow/results/auditor-05/preflight-wait.txt,03-persistence-cow/results/auditor-05/background-stats.txt,03-persistence-cow/results/auditor-05/cleanup.txt
03-persistence-cow | ACCEPTED | coordinator | redis-03-coordinator | 03-persistence-cow/results/acceptance.md
05-rdb-cow-thp | PROPOSED | owner | redis-05-owner | README.md
05-rdb-cow-thp | CONFIRMED | owner | redis-05-owner | 05-rdb-cow-thp/design.md
05-rdb-cow-thp | EXECUTED | executor | redis-05-executor | 05-rdb-cow-thp/run.sh,05-rdb-cow-thp/compose.yaml,05-rdb-cow-thp/cow.py,05-rdb-cow-thp/record.py,05-rdb-cow-thp/README.md,05-rdb-cow-thp/results/executor-01/preflight.txt,05-rdb-cow-thp/results/executor-01/environment.txt,05-rdb-cow-thp/results/executor-01/fresh.txt,05-rdb-cow-thp/results/executor-01/after-reset.txt,05-rdb-cow-thp/results/executor-01/docker-events.txt,05-rdb-cow-thp/results/executor-01/docker-event-replay.txt,05-rdb-cow-thp/results/executor-01/host-load.txt,05-rdb-cow-thp/results/executor-01/verification.txt,05-rdb-cow-thp/results/executor-01/cleanup.txt
05-rdb-cow-thp | AUDITED | auditor | redis-05-auditor | 05-rdb-cow-thp/results/audit-01.md,05-rdb-cow-thp/results/auditor-01/author-recompute.txt,05-rdb-cow-thp/results/auditor-02/environment.txt,05-rdb-cow-thp/results/auditor-02/fresh.txt,05-rdb-cow-thp/results/auditor-02/after-reset.txt,05-rdb-cow-thp/results/auditor-02/docker-events.txt,05-rdb-cow-thp/results/auditor-02/docker-event-replay.txt,05-rdb-cow-thp/results/auditor-02/host-load.txt,05-rdb-cow-thp/results/auditor-02/verification.txt,05-rdb-cow-thp/results/auditor-02/cleanup.txt
05-rdb-cow-thp | ACCEPTED | coordinator | redis-05-coordinator | 05-rdb-cow-thp/results/acceptance.md
06-sentinel-failover | PROPOSED | owner | redis-06-owner | README.md
06-sentinel-failover | CONFIRMED | owner | redis-06-owner | 06-sentinel-failover/design.md
06-sentinel-failover | FAILED | executor | redis-06-executor | 06-sentinel-failover/results/executor-01/diagnosis.md,06-sentinel-failover/results/executor-01/environment.txt,06-sentinel-failover/results/executor-01/fresh.txt,06-sentinel-failover/results/executor-01/docker-events.txt,06-sentinel-failover/results/executor-01/cleanup.txt
06-sentinel-failover | IMPLEMENTED | executor | redis-06-executor | 06-sentinel-failover/run.sh,06-sentinel-failover/compose.yaml
06-sentinel-failover | FAILED | executor | redis-06-executor | 06-sentinel-failover/results/executor-02/diagnosis.md,06-sentinel-failover/results/executor-02/environment.txt,06-sentinel-failover/results/executor-02/fresh.txt,06-sentinel-failover/results/executor-02/docker-events.txt,06-sentinel-failover/results/executor-02/cleanup.txt
06-sentinel-failover | EXECUTED | executor | redis-06-executor | 06-sentinel-failover/run.sh,06-sentinel-failover/compose.yaml,06-sentinel-failover/README.md,06-sentinel-failover/results/executor-03/environment.txt,06-sentinel-failover/results/executor-03/fresh.txt,06-sentinel-failover/results/executor-03/after-reset.txt,06-sentinel-failover/results/executor-03/docker-events.txt,06-sentinel-failover/results/executor-03/verification.txt,06-sentinel-failover/results/executor-03/cleanup.txt
06-sentinel-failover | AUDITED | auditor | redis-06-auditor | 06-sentinel-failover/results/audit-01.md,06-sentinel-failover/results/auditor-01/environment.txt,06-sentinel-failover/results/auditor-01/replay.txt,06-sentinel-failover/results/auditor-01/docker-events.txt,06-sentinel-failover/results/auditor-01/container-activity.txt,06-sentinel-failover/results/auditor-01/verification.txt,06-sentinel-failover/results/auditor-01/cleanup.txt
06-sentinel-failover | ACCEPTED | coordinator | redis-06-coordinator | 06-sentinel-failover/results/acceptance.md
```

## 待协调

Redis 02 第一批的复位轮有 MySQL 容器重叠，第二批只归档首轮。两批历史证据均保留。正式结果采用第三批和独立审核批次，项目及端口已释放。

Redis 03 作者和独立审核均已释放 Compose 项目、专用数据目录及 13479、13480。前四次审核尝试保留供追溯，第五批用于正式签收。[作者清理](03-persistence-cow/results/executor-04/cleanup.txt) · [第五批审核清理](03-persistence-cow/results/auditor-05/cleanup.txt)

### Redis 05 前置环境探针

补测范围已确认并单独立项为 [Redis 05](05-rdb-cow-thp/design.md)。下列环境探针为 THP 对照提供了可行性证据。

**环境探针已通过。** 当前 Docker Desktop Linux arm64 上，以[原实验的 Redis 7.4.7 镜像](03-persistence-cow/compose.yaml)运行一次性 Compose 容器，使用 `network_mode: none`、临时文件系统和 Unix socket。每臂启动新进程，禁用持久化，执行 `redis-benchmark -s "$sock" -n 4096 -c 4 -P 16 -r 100000000 -d 4096 -t set -q`，1 秒后读进程状态。模式 `yes` / `no` 对应 `THP_enabled=0` / `1`，`AnonHugePages` 分别为 4,096 / 30,720 KiB，VM 策略前后均为 `[always] madvise never`。探针退出 0，项目容器、网络、卷均为空。[Redis 7.4.7 配置](https://github.com/redis/redis/blob/7.4.7/redis.conf#L1270-L1278) · [Linux 进程 THP 说明](https://docs.kernel.org/admin-guide/mm/transhuge.html#process-thp-controls)
