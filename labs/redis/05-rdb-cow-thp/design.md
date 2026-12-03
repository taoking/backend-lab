# Redis 05 · RDB 保存时的写入覆盖与透明大页

用户确认推进 Redis 05，沿用 Redis 7.4.7、Python 和两阶段对照。设计者 `redis-05-owner`。本题以 Redis 03 的 RDB 实验为基线，新增零业务写入与进程级 THP 两项对照，深度为 L2。[原实验设计](../03-persistence-cow/design.md)

## 环境与固定输入

- 沿用 Redis 7.4.7 Alpine 和 Python 3.12.12 Alpine 及原实验的精确镜像摘要。Linux arm64 Docker VM，Compose 项目 `lab-redis`，回环端口 `13479`。测试客户端走项目私网。Redis 限 2 CPU、768 MiB，客户端限 2 CPU、256 MiB。使用本题专用的 `.lab-data/redis-05/`，每次播种前从空库和空 RDB 文件状态开始。[原镜像配置](../03-persistence-cow/compose.yaml)
- 每臂以固定种子生成 32,768 个等长键，每值 4,096 字节，逻辑载荷 128 MiB。选用相同的不可轻易压缩值和原始字符串对象形态，核对键数、长度、对象编码及输入种子。关闭 TTL、内存淘汰、AOF 和自动快照，使用手工 `BGSAVE`，RDB 参数与挂载在各臂一致。
- 各臂启动新的 Redis 进程，避免上一臂的写入与分配历史进入下一臂。固定播种后静置 1 秒、探针节奏及 `rdb-key-save-delay=200` 微秒。逐键保存测试延时只用于让 2 秒的写窗完整落在子进程存续期。[Redis 7.4.7 的保存测试延时](https://github.com/redis/redis/blob/7.4.7/src/rdb.c#L1132-L1140)

## 对照与机制观测

| 阶段 | 实验臂 | 自变量 | 固定条件 |
| --- | --- | --- | --- |
| A 写入覆盖 | 零写入、集中写、分散写 | 从零写入增加业务写入。集中与分散之间只改变目标键覆盖 | `disable-thp yes`，相同数据、子进程观察窗、采样节奏。集中和分散均计划 4,000 次等长 `SETRANGE` |
| B 透明大页 | `disable-thp yes`、`disable-thp no` | Redis 启动参数 `disable-thp` | 两臂同一分散写轨迹、配额、数据、观察窗和启动后流程。宿主及 Docker VM 的全局 THP 策略保持一致 |

每臂只触发一次 RDB 后台保存。收到开始应答并确认 `rdb_bgsave_in_progress=1` 后，打开固定 2 秒的观测窗。写入组按每 10 ms 一批、每批 20 次等长修改发送 4,000 次。集中组循环更新 32 个键，分散组遍历 4,000 个不同键。两组使用同样的偏移与二进制写值序列。零写入组在相同窗内执行相同观察流程，记录实际 `SETRANGE` 应答数为零。每批记录单调时钟下计划、发送和应答、目标范围与应答数，可由原始记录重算窗内成功量。观察窗两端均核对同一 Redis 实例和唯一子任务仍存活。任务完成后复核 `rdb_last_bgsave_status=ok`、`total_forks` 恰增一，并记录 `rdb_last_cow_size`。

Fork 后父子共享内存页，重叠期的页更新可能触发写时复制。由 `INFO persistence` 记录进行中的 `current_cow_size`、`current_cow_peak` 和最终 `rdb_last_cow_size`，按 Redis 子进程报告的私有脏页估计峰值解释，另以同一观测节奏采集容器 cgroup `anon`、`file` 与 `memory.current` 供诊断。每轮给出集中写、分散写相对零写入的差值，两个写入组之间以配对差值为主要指标。容器总内存可受 RDB 文件页缓存影响，按 `anon`、`file` 的读数解释。键数控制写入覆盖，物理页数受分配与实际映射影响。[Redis COW 指标](https://redis.io/docs/latest/commands/info/) · [Redis 7.4.7 子进程取值](https://github.com/redis/redis/blob/7.4.7/src/childinfo.c#L90-L112)

THP 两臂记录播种后、触发前和观察窗结束后父进程的 `THP_enabled` 与 `AnonHugePages`，优先采集 `/proc/<pid>/smaps_rollup`，不可用时从 `smaps` 求和。记录 VM 基本页、PMD 大页大小和全局策略。要求 `yes/no` 对应的进程标记分别为 `0/1`，且保存前允许 THP 的一臂实际 `AnonHugePages` 至少多一个该 VM 的 PMD 大页。进程在配置生效前可能已经分配少量大页，记录实际值。该测量验证干预生效以及与 COW 的配对关系，单独解释汇总值无法定位具体业务键触发了哪些页拆分。[Redis 7.4.7 THP 配置](https://github.com/redis/redis/blob/7.4.7/redis.conf#L1270-L1278) · [Linux 进程级 THP 控制](https://docs.kernel.org/admin-guide/mm/transhuge.html#process-thp-controls)

## 有效性、反例与复跑

- 每臂必须符合版本、键数、持久化配置及时间窗约束，单次 `BGSAVE` 成功。两写入组窗内完成至少 3,960 次且数量相差不超过 40，集中组覆盖 32 键，分散组的唯一键数等于其窗内写入数。THP 两臂执行相同计划，除上述门槛外，按批核对成功覆盖。实例身份、进程探针或写入窗口不成立则保留批次并说明原因，使用新批次补测。
- 预期等量写入时分散组 COW 高于集中组，零写入组给出该后台任务的基线。有效配对持平或反向时报告反例及内部读数，检验在当前页布局和采样口径下能否解释。如果两种机制仍无法区分，记录证据不足并补采相应观测。
- THP 两臂比较 `no − yes` 的 COW 原始字节差，预期方向开放。有效配对在同一方向复现且大页状态确有差异时，报告本环境的关联方向与幅度。接近或方向不稳定时，保留每对差值和大页状态，最多说明本次边界内未观察到稳定差异。未实现大页状态对照时归为干预不足。
- 实施者和独立审核员各取得一轮空环境及一轮复位后的完整矩阵，共四轮。阶段 A 在空环境按零、集中、分散，复位后反序。阶段 B 空环境先 `yes`、后 `no`，复位后反序。每轮阶段 A 先于 B。`reset` 清理剩余实例的逻辑库、RDB 文件和临时采样状态并核对实例身份，下一轮依照矩阵另开受测进程。运行命令有限时，失败批次保留并独立归档。
- 为正式矩阵保留独占窗口。开始前和结束后检查项目及端口，期间记录其他容器运行状态、Docker 容器启动/退出事件和宿主可见负载。其他重型实验与测量窗重叠时保留原记录并补跑受影响配对。交付 `up / seed / run / reset / down`，验收须核实容器、网络、卷、专用数据目录和端口释放。
