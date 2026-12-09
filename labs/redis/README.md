# Redis 研究路线

[任务计划](plan.md) · [面试索引](interview.md) · [专题知识地图](../../governance/research.md)

| 研究问题 | 先修节点 | 机制与工程场景 | 第一手资料 | 证据与优先级 |
| --- | --- | --- | --- | --- |
| [01 相同 GET 请求速率下，值大小怎样影响延迟](01-value-size-latency/README.md) | RESP、字符串编码、TCP、延迟分位数 | 大响应从命令执行到客户端收到完整值，常规小请求与其共享服务端 | [GET](https://redis.io/docs/latest/commands/get/) · [7.4.7 命令执行](https://github.com/redis/redis/blob/7.4.7/src/server.c#L3245-L3374) · [延迟诊断](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/latency/) | 首题已验收。400 请求/秒档独立复跑的四组对照均达门槛。[验收](01-value-size-latency/results/acceptance.md) |
| 热点集中到单键时，如何区别流量倾斜与大值传输 | 01 的对照和测量方法，键分布与分片 | 等值大小下改变访问分布，定位单键或单分片热点 | [Cluster 规范](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/) | 待选题。需要先确定单实例或分片对照 |
| [02 不同访问模式下，LRU 与 LFU 怎样影响命中率、回源负载和请求延迟](02-eviction-policy/README.md) | 内存上限、淘汰统计、缓存未命中回源 | 在稳定热点、一次性扫描和热点切换中，比较相同内存预算下的策略表现 | [Redis 淘汰策略](https://redis.io/docs/latest/develop/reference/eviction/) | 已验收。LFU 在稳定热点与扫描期减少回源，LRU 在热点切换初期恢复更快。[验收](02-eviction-policy/results/acceptance.md) |
| [03 RDB 快照与 AOF 重写如何产生 Fork 暂停和 COW 内存开销](03-persistence-cow/README.md) | Redis 后台持久化、进程页表、写时复制 | 单独触发两种后台任务，测 Fork 与邻近探针延迟，再用等速集中写和分散写比较 COW，另做关键数据恢复核验 | [持久化](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/) · [观测指标](https://redis.io/docs/latest/commands/info/) | 已验收。大数据档的 Fork 中位数更高，分散写的 COW 更大，重启标记符合两种持久化边界。[验收](03-persistence-cow/results/acceptance.md) |
| [04 TTL 集中过期与回源峰值](04-ttl-jitter/README.md) | Cache-Aside、绝对过期时间、限并发回源 | 固定请求轨迹、回源容量与平均过期时点，比较同时到期与打散到期 | [PEXPIREAT](https://redis.io/docs/latest/commands/pexpireat/) | 已验收。打散到期降低回源峰值和应用失败。[验收](04-ttl-jitter/results/acceptance.md) |
| [05 RDB 保存时的写入覆盖与透明大页](05-rdb-cow-thp/README.md) | 03 的 RDB 与写时复制对照 | 以零业务写入衡量后台保存的 COW 基线，再分别隔离写入覆盖与进程级 THP | [Redis INFO](https://redis.io/docs/latest/commands/info/) · [Linux THP](https://docs.kernel.org/admin-guide/mm/transhuge.html#process-thp-controls) | 已验收。四轮分散写比集中写多约 15.4 MiB，THP 配对的整次保存 COW 差异为 64–188 KiB。[独立审核](05-rdb-cow-thp/results/audit-01.md) · [验收](05-rdb-cow-thp/results/acceptance.md) |
| [06 Sentinel 切换时，哪些已确认写入能在新主上读到](06-sentinel-failover/README.md) | 异步复制、复制偏移、客户端重连 | 区分旧主的写入应答、副本确认与新主的数据结果 | [复制](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/) · [Sentinel](https://redis.io/docs/latest/operate/oss_and_stack/management/sentinel/) · [WAIT](https://redis.io/docs/latest/commands/wait/) | 已验收。12 臂旧主均返回 `OK`，阻断六臂目标键均缺失，阻断 `WAIT` 均为 0。[验收](06-sentinel-failover/results/acceptance.md) |

本轮以 Redis 7.4.7 的单实例为基线。每次领取新题、调整版本、复跑失败或季度复盘时，回查以上节点及其证据缺口。01 使用合成缓存值，生产工作负载和真实故障时间线暂缺。

## 共享环境

方向端口段为 13400–13499，Compose 项目为 `lab-redis`。测量走 Docker 私有网络。01、02 使用 `127.0.0.1:13479`，04 使用 `127.0.0.1:13481`，三题关闭持久化。03 的 RDB 与 AOF 分别使用 13479、13480。05 复用 RDB 回环 13479，使用自己的持久化目录。[03 环境设计](03-persistence-cow/design.md#实验问题与环境) · [05 环境设计](05-rdb-cow-thp/design.md#环境与固定输入) · [资源与清理](plan.md)
