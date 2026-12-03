# Redis 03 独立审核

审核员 `redis-03-auditor` 于 2026-12-03（Asia/Singapore）审核实施提交 `4ec44c7`。受审运行文件 SHA-256 与作者正式批 `executor-04` 记录一致。预注册设计和 Redis 方向共享环境与 `19f2aa5` 一致。

decision PASS

## 静态核对

- Compose 锁定 Redis 7.4.7 与 Python 3.12.12 镜像摘要。RDB、AOF 分容器、分目录、分端口，采样串行。每台 Redis 限 2 CPU、768 MiB。五步入口检查项目归属与实验目录标记。两模式均关闭自动快照。AOF 固定 `everysec`、关闭自动重写并启用 RDB 格式基底。[设计](../design.md) · [Compose](../compose.yaml) · [入口与清理](../run.sh)
- 自然 Fork 比较 4,096 与 32,768 个等长键，固定种子和 4 KiB raw 值。首轮和复位轮均分别采集每档三次。独立连接按 4 ms 周期发 PING。计划、发送和应答时序用于重算触发前后窗口。触发回复、Fork 计数、父进程 Fork 耗时、探针 RTT 和首次轮询观察空闲的耗时分别保留。[自然 Fork 和探针](../bench.py#L182) · [Redis 7.4.7 Fork 计时](https://github.com/redis/redis/blob/7.4.7/src/server.c#L5991-L6022)
- COW 两臂用相同大档种子和 `SETRANGE`，分别循环更新 32 键与分散更新 4,000 键。2 秒窗口两端确认同一子任务活跃，按批次应答重算写量及唯一键数。200 µs 逐键保存测试延时用于 COW 臂，按 Linux 启动时间将 Redis 和 cgroup 采样对齐。Redis COW 值为子进程上报的估计峰值。容器总内存、anon 与 file 各有基线和峰值。[写入与采样实现](../bench.py#L288) · [容器采样](../sample-memory.sh) · [Redis 7.4.7 COW 峰值](https://github.com/redis/redis/blob/7.4.7/src/childinfo.c#L90-L104)
- 恢复测试在 Fork 前后写不同标记。AOF 后置写入与 `WAITAOF 1 0 5000` 共用一个连接。两模式记录重启前后 `run_id`、键数和标记值。RDB 还比对 `dump.rdb` 的大小与哈希，AOF 记录与 manifest 匹配的基底和增量文件。[恢复实现](../bench.py#L398) · [文件和重启](../run.sh#L125) · [WAITAOF 连接语义](https://redis.io/docs/latest/commands/waitaof/)

## 复跑及结果

本报告以 `auditor-05` 和 `executor-04` 为正式对照。前四批分别记录 PostgreSQL 重叠、3,920 次窗内应答低于 99% 门槛、AIBI 重叠和 Testcontainers 重叠。原始输出与清理均留档。[首次重叠](auditor-01/diagnosis.md) · [第二批写量](auditor-02/diagnosis.md) · [第三批重叠](auditor-03/diagnosis.md) · [第四批重叠](auditor-04/diagnosis.md)

`auditor-05` 在 RabbitMQ 归还 Docker 采样窗口后启动，启动前与事件流订阅后分别检查运行容器。实验端口、专用目录及本方向容器、网络和卷均空。正式窗口记录 82 条实时事件、57 条回放事件和 179 次快照。启动与退出事件均属 `lab-redis`。取证时 Docker 中只有本实验运行。运行环境为 Docker 29.4.2、Compose v5.1.3、Linux aarch64，基本页 4 KiB，THP 为 `always`，PMD 大页 2 MiB，数据目录挂载类型为 `fakeowner`，容器采样来自 cgroup v2。OOM 事件及 cgroup OOM 计数均为 0。[环境](auditor-05/environment.txt) · [窗口核对](auditor-05/preflight-wait.txt) · [实时事件](auditor-05/docker-events.txt) · [回放](auditor-05/docker-event-replay.txt) · [快照](auditor-05/docker-ps.txt) · [背景观测](auditor-05/background-stats.txt)

RDB、AOF 的初始 `run_id` 分别为 `d68c61f4e0000bdaebd6a0648992054300ab8d82`、`79f0cc1962623dbec916e452f8bc3cdf7e3412c2`。两轮六个进程标识与作者正式批的六个标识均不同。`reset` 保留首轮恢复的两个进程并清空 DB0，随后播种来自同一个种子。独立首轮及复位轮各取得 12 次自然 Fork、4 个 COW 臂和 2 个恢复断言，两轮退出 0。[首轮](auditor-05/fresh.txt) · [复位轮](auditor-05/after-reset.txt) · [四轮独立重算](auditor-05/verification.txt)

| 审核轮次 | 模式 | 16 MiB 三次 Fork（中位数），µs | 128 MiB 三次 Fork（中位数），µs | 触发至观察空闲 16 / 128 MiB，ms |
| --- | --- | --- | --- | --- |
| 首轮 | RDB | 1016, 1187, 1036（1036） | 1892, 3118, 1440（1892） | 215.9–292.3 / 1329.5–1549.6 |
| 首轮 | AOF | 827, 939, 1125（939） | 3221, 3448, 2877（3221） | 215.7–267.2 / 1314.8–1337.4 |
| 复位轮 | RDB | 1087, 973, 1300（1087） | 3510, 3785, 3295（3510） | 208.1–267.6 / 1332.3–1353.4 |
| 复位轮 | AOF | 378, 1298, 1171（1171） | 2420, 3771, 3002（3002） | 195.3–264.3 / 1224.1–1260.5 |

两位操作者的八个模式内对照方向一致。数据从 16 MiB 增至 128 MiB，Fork 中位数范围由 739–1171 µs 增至 1892–3510 µs。审核的 24 次触发中，前后 1 秒 PING RTT P99 上升 3 次、下降 21 次、相同 0 次，12,000 个窗口内计划探针漏发 2 次。4 ms 探针节奏和 1 秒聚合窗口对短尖峰的分辨力有限。重算附有各次 P95、P99、最大值和漏发。后台时长为触发到首次轮询看到空闲的时间，包含轮询识别开销。[探针原始数据](auditor-05/fresh.txt) · [复位时序](auditor-05/after-reset.txt) · [重算值](auditor-05/verification.txt)

| 审核轮次 | 模式 | 写分布 | 窗内写入 / 唯一键 | Redis COW，MiB | 容器基线 / 峰值，MiB | anon，MiB | file，MiB |
| --- | --- | --- | --- | ---: | --- | --- | --- |
| 首轮 | RDB | 集中 | 4,000 / 32 | 1.77 | 180.79 / 186.90 | 171.42 / 173.02 | 5.93 / 9.94 |
| 首轮 | RDB | 分散 | 4,000 / 4,000 | 17.19 | 180.21 / 202.27 | 171.53 / 188.68 | 5.95 / 9.92 |
| 首轮 | AOF | 集中 | 4,000 / 32 | 1.82 | 310.12 / 187.40 | 172.23 / 174.04 | 134.91 / 9.54 |
| 首轮 | AOF | 分散 | 4,000 / 4,000 | 17.38 | 310.47 / 202.71 | 172.28 / 189.67 | 134.93 / 9.56 |
| 复位轮 | RDB | 集中 | 4,000 / 32 | 1.85 | 174.45 / 181.30 | 171.60 / 173.29 | 0.00 / 4.00 |
| 复位轮 | RDB | 分散 | 4,000 / 4,000 | 17.23 | 175.10 / 196.38 | 171.65 / 188.91 | 0.02 / 4.04 |
| 复位轮 | AOF | 集中 | 4,000 / 32 | 1.86 | 304.57 / 181.88 | 172.29 / 174.13 | 129.38 / 3.96 |
| 复位轮 | AOF | 分散 | 4,000 / 4,000 | 17.34 | 305.02 / 196.95 | 172.34 / 189.70 | 129.40 / 4.04 |

审核各 COW 臂在 2 秒内完成 4,000 次写入，全部达到 99% 门槛，各对照组差异不超过 1%。四轮集中写 COW 为 1.77–1.86 MiB，分散写为 17.17–17.42 MiB。审核容器采样最大相邻间隔为 60 ms，峰值按实际采样计。AOF 部分对照的 file 基线约 129 MiB，进入重写后显著降低，容器总内存采样峰值可低于基线。Redis COW 和 anon 两组读数仍显示分散写占用更高。键数用于控制访问覆盖，物理页映射取决于当时的分配布局。[审核内存重算](auditor-05/verification.txt)

独立两轮的 RDB 均只恢复前置标记，DB0 为 4,097 键，重启前后 `dump.rdb` 大小与哈希一致。两轮 AOF 的 `WAITAOF` 都返回 `[1, 0]`，重启后恢复两个标记与 4,098 键，基底和增量文件清单与 manifest 一致。恢复口径为有序重启和本地 AOF 同步确认。生产断电风险、其他刷盘策略及跨环境绝对时延需要各自验证。[首轮恢复](auditor-05/fresh.txt) · [复位恢复](auditor-05/after-reset.txt) · [服务日志](auditor-05/redis-server.txt)

## 检查与清理

已实际执行两个 Shell 文件的 `sh -n`、Python AST 解析、Compose 配置、五步独立复跑、四轮 JSON 重算和仓库 10 项测试，均通过。追加审核事件后，`python3 scripts/lab.py --base 4ec44c7` 和 `git diff --cached --check` 均通过。复跑结束后，13479 和 13480 均无监听，实验容器、网络、卷及本题数据目录均已清除。[清理](auditor-05/cleanup.txt)
