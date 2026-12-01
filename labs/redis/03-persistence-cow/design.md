# Redis 03 · RDB、AOF、Fork 与写时复制

## 实验问题与环境

用户已确认使用 Python，在 Redis 7.4.7 上分别验证 RDB 快照和 AOF 重写的 Fork 暂停、固定写入量下的 COW 内存差异和重启恢复边界。固定 Redis 7.4.7 Alpine 和 Python 3.12.12 Alpine 的镜像摘要，沿用方向编排的版本。测试客户端经 Docker 私有网络访问两台独立、串行采样的 Redis 服务。Compose 项目为 `lab-redis`，RDB 服务与 AOF 服务分别仅发布 `127.0.0.1:13479` 和 `127.0.0.1:13480`。每台 Redis 限 2 CPU、768 MiB，客户端限 2 CPU、256 MiB。文件放在工作树 `.lab-data/redis-03/` 下本次实验专用的 RDB 与 AOF 目录，采样记录 Docker VM 架构、页大小、THP、挂载和 cgroup 口径。记录两阶段容器活动与事件，正式采样与其他实验负载错开。

| 模式 | 固定设置 | 手工触发 |
| --- | --- | --- |
| RDB | `save ""`、`appendonly no`，单独的 `dump.rdb` | `BGSAVE` |
| AOF | `save ""`、`appendonly yes`、`appendfsync everysec`、`auto-aof-rewrite-percentage 0`、`aof-use-rdb-preamble yes` | `BGREWRITEAOF` |

使用默认的 RDB 格式 AOF 基底，加 Redis 7 的增量 AOF 和 manifest。固定同样的对象形态、压缩选项和底层文件系统。关闭键过期与淘汰，不启用外部复制。三种验证的性能数据按模式内比较。记录实际配置与目录，否则该批缺少归因依据。[Redis 持久化](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/) · [Redis 7.4.7 配置](https://github.com/redis/redis/blob/7.4.7/redis.conf)

## 对照与预期

1. **Fork 与邻近请求延迟。** 两种模式分别测试 4,096 和 32,768 个等长键，每个值 4 KiB，逻辑载荷为 16 和 128 MiB。用固定种子生成不可轻易压缩的值，保持对象形式一致，记录实际 `used_memory`、RSS 和键数。每档至少三个自然 Fork，`rdb-key-save-delay=0`，保持无业务写入，其余设置固定。Python 在独立持久连接用相同节奏发送小探针，按单调时钟记录触发前后至少各 1 秒的计划发送时间、实际发送及完整返回时间。记录相同长度窗的 P95/P99、最大延迟、漏发和触发相对时序，并分列 `latest_fork_usec`、子进程总耗时和 `total_forks` 差值。预期大数据占用更多页，Fork 用时中位数可能更高。邻近探针的尾部是否出现尖峰以实际采样为准。[Redis INFO 字段](https://redis.io/docs/latest/commands/info/)
2. **COW 与写入范围。** 两种模式分别只用 128 MiB 档做集中组和分散组。先让备份子进程进入运行态，再于固定 2 秒内对已存在的 4 KiB 原始字符串发送计划 4,000 次等长 `SETRANGE`，不扩大对象长度。集中组循环修改 32 个键，分散组遍历 4,000 个互异键，键名等长，写入字节数和投放节奏相同。两端点确认同一子任务仍在运行，按成功应答核对总写入量和实际唯一键数。为留出重叠窗口，两组都设 `rdb-key-save-delay=200` 微秒，仅用于 COW 对照。AOF 的 RDB 格式基底走相同保存代码。按固定间隔采集 Redis COW 当前值和峰值，任务结束读取对应的 `rdb_last_cow_size` 或 `aof_last_cow_size`，同时记录 Linux 容器内存基线与采样峰值，有条件时记录 anon/file 拆分。预期分散更新触及更多页面，在相同成功写入量下产生更多 COW。内存控制组的后台总耗时仅用于核对重叠窗口，保留自然 Fork 批次单独解释延迟。[保存测试延时实现](https://github.com/redis/redis/blob/7.4.7/src/rdb.c#L1132-L1140) · [AOF 基底保存实现](https://github.com/redis/redis/blob/7.4.7/src/aof.c#L2187-L2214) · [字符串更新实现](https://github.com/redis/redis/blob/7.4.7/src/t_string.c#L395-L448)
3. **重启恢复。** 使用标记键区分 Fork 前后写入。先写旧值或前置标记，再等待后台任务已接受并完成 Fork，随后写后置标记。等持久化任务成功，RDB 使用无附加快照的正常重启，预期恢复前置标记而后置标记缺失。AOF 在后置写入的同一连接检查 `WAITAOF 1 0 5000` 的返回值，重启后核对两种标记均恢复。各模式保存文件清单、尺寸、AOF manifest 和重启前后 `run_id` 与关键键断言。恢复场景为有序重启。[WAITAOF](https://redis.io/docs/latest/commands/waitaof/)

## 有效性、复跑与留证

- 每个性能臂触发前相关持久化任务为空闲，触发返回开始且 `total_forks` 恰增一。任务状态成功、参考配置一致、无客户端错误或容器 OOM。Fork 探针原始时序可定位到触发，漏发和调度另计。COW 配对在两端均证实子进程存活，两侧成功写入均达计划量的 99% 且相差不超过 1%，覆盖键数符合轨迹。记录窗口边界、完成计数、各模式对照和不成立原因。组内写入重叠不足时保留结果并报告。
- 首跑和复位重跑分别完整验证，允许性能数字随系统调度波动。Fork 比较数据规模与 Fork 耗时方向，COW 比较写入覆盖与同模式 COW 方向。方向不稳定或低于观测噪声时列出每轮原值及相反结果。恢复断言、计划矩阵、写入覆盖与有效性条件在实施与独立复跑间需一致，进程身份记录用于区分真正重启和独立实例。
- 提供 `up / seed / run / reset / down`。环境空启动、复位重跑和资源清理分开留原始日志。除恢复验证需要的主动重启，复位应保留已有容器和 Redis 进程，并重建逻辑状态与同源种子。若 `run` 尾部做恢复重启，后续 `reset` 保留的是恢复后的实例。单批使用专用数据目录，确认 `down` 后容器、网络、卷、端口与本题临时文件均已释放。
