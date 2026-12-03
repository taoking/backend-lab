# Redis 05 · RDB 保存时的写入覆盖与透明大页

RDB 保存期间，等量写入如果触及更多仍与子进程共享的内存页，写时复制开销可能更高。首轮等量覆盖 4,000 键和 32 键，Redis 记录的峰值差为 `17,907,712 − 1,703,936 = 16,203,776` 字节。这个 L2 实验另以同一分散写轨迹比较 Redis 进程级 THP 状态。[预注册设计](design.md) · [首轮原始记录](results/executor-01/fresh.txt)

## 环境配置

[Compose](compose.yaml) 锁定 Redis 7.4.7 Alpine 和 Python 3.12.12 Alpine 的镜像摘要，Redis 限 2 CPU、768 MiB，客户端限 2 CPU、256 MiB。项目名为 `lab-redis`，客户端经 Compose 私网发送 RESP，另外发布本机回环端口 `127.0.0.1:13479`。数据文件和临时输入存于当前工作树的 `.lab-data/redis-05/`。Redis 关闭自动快照、AOF、内存淘汰和主动碎片整理，使用手工 `BGSAVE`。

Python 客户端使用 Redis Alpine 用户的 UID/GID 加入 Redis 的 PID namespace，读取 Redis 父进程的 `status`、`smaps_rollup` 和 cgroup v2 的 `memory.stat`、`memory.current`。读取 `smaps_rollup` 失败时逐段汇总 `smaps`。Compose 无额外权限，THP 开关仅由 Redis 进程启动参数控制。实测需要支持进程级 THP 的 Linux；THP 两臂还需要 VM 的全局配置与实际内存布局能产生预注册的大页差距。[权限预检](results/executor-01/preflight.txt) · [实测环境](results/executor-01/environment.txt)

## 测试代码

[客户端](cow.py) 复用 Redis 03 的 RESP2 连接、应答解析和单调时钟调度。固定种子生成 32,768 个等长键，每个键装入同一份不可轻易压缩的 4,096 字节值，逻辑载荷为 128 MiB。导入后抽检三键的长度、`raw` 编码、值和无 TTL，核对全库键数与带过期键数。实际写入将固定的 16 字节二进制片段覆盖到偏移 32，值长度保持不变。

每臂以空库、新 Redis 进程和空 RDB 目录起步，从最后一个播种应答起静置至少 1 秒，进程确认 `BGSAVE` 已启动且有唯一子任务后开启 2 秒窗。集中臂循环写 32 键，分散臂依计划遍历 4,000 键，均每 10 ms 计划发出 20 条。零写臂保持相同观察节奏并核对服务端 `SETRANGE` 命令数。窗口用独立连接每 50 ms 探查 `INFO persistence`、子进程 PID 和启动刻度以及 Redis cgroup。记录每批计划时间、发送时间、目标键编号和每条成功应答的单调时钟时间；可以按窗端点重算成功数和覆盖。

## 运行命令

在实验目录和独占 Docker 窗口执行。先准备 Compose 中固定摘要的镜像，确保项目空闲且端口可绑定。

```sh
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

`up` 用实际 Python 客户端走 RESP `PING` 验证服务。`seed` 构造确定性输入，`run` 每臂重新创建 Redis 进程、导入输入并执行实验，因此两条命令之间可以人工停留。`reset` 保留最后一臂的 Redis 进程，核对同一 `run_id` 下清空逻辑库、RDB 文件和临时输入。第二轮从阶段 A 开始，A、B 各自按反序执行。`down` 释放本题容器、网络、端口和专用数据目录。

`python3 record.py results/local-01` 串行执行上述命令并保留日志，目录须为新路径。记录包含每秒宿主可见负载和 Docker 容器快照、Docker 容器启动与退出事件，以及事件回放。实验窗与 Docker 事件可用各窗的 UTC 时间对齐。失败批次留存后应另开目录补测。

## 预期现象

- 阶段 A 固定 `disable-thp yes`。零写臂给出 COW 基线，预计分散和集中之间出现正的 COW 差值。有效的反向或无差异结果需结合 COW、输入覆盖和 cgroup 分量判断。
- 阶段 B 固定分散写轨迹。要求 `disable-thp yes/no` 的 `THP_enabled` 分别为 0 和 1，允许臂触发前的 `AnonHugePages` 至少多一个 VM 的 PMD 大页。COW 差值的方向由实测确定。
- 写入臂分别至少完成 3,960 次窗内写入，配对写量相差至多 40。集中臂覆盖 32 键，分散臂成功数等于唯一键数。THP 两臂还需按批核对实际成功覆盖。窗两端须观察到同一 Redis 与子进程，且每臂仅一次后台保存并成功收尾。[预注册判据](design.md#有效性反例与复跑)

## 真实运行结果

2026-12-03 在 macOS Docker Desktop 的 Linux arm64 VM 实测。内核为 `6.12.76-linuxkit`，基本页 4,096 字节，PMD 大页 2,097,152 字节，THP 全局模式为 `[always] madvise never`。两轮共 10 个不同的 Redis `run_id`。每臂恰增一次 Fork，`rdb_last_bgsave_status=ok`，保存前后维持预注册配置。复位将首轮最后一个实例的 32,768 键清为 0，并删除 `dump.rdb`，`run_id` 保持一致。[环境](results/executor-01/environment.txt) · [首轮](results/executor-01/fresh.txt) · [反序复位轮](results/executor-01/after-reset.txt) · [逐批重算](results/executor-01/verification.txt)

| 轮次 | 实验臂 | 窗内成功 / 唯一键 | 窗内采到的 `current_cow_peak` 最大值，字节 | `rdb_last_cow_size`，字节 |
| --- | --- | ---: | ---: | ---: |
| 首轮 | A 零写入 | 0 / 0 | 1,208,320 | 1,495,040 |
| 首轮 | A 集中 | 4,000 / 32 | 1,458,176 | 1,703,936 |
| 首轮 | A 分散 | 4,000 / 4,000 | 10,211,328 | 17,907,712 |
| 首轮 | B `disable-thp yes` | 4,000 / 4,000 | 10,244,096 | 17,866,752 |
| 首轮 | B `disable-thp no` | 4,000 / 4,000 | 10,264,576 | 18,059,264 |
| 复位 | A 分散 | 4,000 / 4,000 | 10,346,496 | 17,874,944 |
| 复位 | A 集中 | 4,000 / 32 | 1,458,176 | 1,720,320 |
| 复位 | A 零写入 | 0 / 0 | 1,200,128 | 1,474,560 |
| 复位 | B `disable-thp no` | 4,000 / 4,000 | 10,461,184 | 18,010,112 |
| 复位 | B `disable-thp yes` | 4,000 / 4,000 | 10,272,768 | 17,899,520 |

| `rdb_last_cow_size` 配对差，字节 | 首轮 | 复位轮 |
| --- | ---: | ---: |
| A 集中减零写入 | +208,896 | +245,760 |
| A 分散减零写入 | +16,412,672 | +16,400,384 |
| A 分散减集中 | +16,203,776 | +16,154,624 |
| B `disable-thp no` 减 `yes` | +192,512 | +110,592 |

在阶段 B，每轮的两个 THP 臂有 200 个逐批一致的成功覆盖。父进程读数来自 `smaps_rollup`，两个轮次都观察到同样的大页状态。保存前差值为 `(174,080 − 4,096) × 1,024 = 174,063,616` 字节，等于 83 个该 VM 的 PMD 大页。[THP 窗口前后与逐批核对](results/executor-01/verification.txt)

| 阶段 B，两轮 | `THP_enabled` | 播种后 `AnonHugePages`，KiB | 触发前，KiB | 窗结束后，KiB |
| --- | ---: | ---: | ---: | ---: |
| `disable-thp yes` | 0 | 4,096 | 4,096 | 0 |
| `disable-thp no` | 1 | 174,080 | 174,080 | 4,096 |

Docker 实时记录有 74 条启动和退出事件，367 个容器和宿主负载快照，正式运行期只看到本题容器。Docker 事件回放的 59 条与实时流最后 59 条一致，历史查询最多取最近 256 条日志事件。最后清理确认本题容器、网络、卷和目录已释放，回环 13479 可重新绑定。[实时事件](results/executor-01/docker-events.txt) · [事件回放](results/executor-01/docker-event-replay.txt) · [宿主负载](results/executor-01/host-load.txt) · [清理实录](results/executor-01/cleanup.txt) · [Docker 事件查询](https://docs.docker.com/reference/cli/docker/system/events/)

## 原理分析

- Redis 7.4.7 子进程定期读取私有脏页并向父进程报告 COW 估计值。两轮零写入的最终估计峰值仍有约 1.4 MiB，为本题快照期间的基线。分散写比集中写多约 15.4 MiB；延长覆盖的写入会触及更多内存页，键的覆盖数只控制业务输入，实际被复制的页取决于分配和映射。2 秒窗内的 Redis COW 采样峰值低于保存任务结束后记录的峰值，两者对应不同的观测范围。[Redis 子进程报告](https://github.com/redis/redis/blob/7.4.7/src/childinfo.c#L47-L101) · [读取 Private_Dirty](https://github.com/redis/redis/blob/7.4.7/src/zmalloc.c#L814-L872) · [实测重算](results/executor-01/verification.txt)
- 以首轮分散臂为例，窗口端点之间 cgroup 总内存增 21,102,592 字节，`anon` 增 17,006,592 字节，`file` 增 3,706,880 字节。RDB 期间的容器总内存同时受匿名内存、文件页缓存和其他 cgroup 开销影响。实际排查可同时看 Redis 的 COW 估计和 cgroup 的 `anon`、`file`。[实测端点](results/executor-01/verification.txt)
- THP 允许臂两轮的最终 COW 分别高 188 KiB 和 108 KiB。两轮窗口内该臂的 Redis cgroup `anon_thp` 从 174,063,616 降至 4,194,304 字节，与父进程 `AnonHugePages` 明显回落同时出现。观测支持在本环境获取了实际大页对照，且最终 COW 有同向的小幅上升。父进程和 cgroup 汇总只能显示大页记账变化，具体键、页表操作和内核事件需要更细粒度的追踪。进程禁用 THP 后也可读到启动前期已分配的大页，因此同时核对了模式标记和实际 `AnonHugePages`。[Redis 进程级 THP 开关](https://github.com/redis/redis/blob/7.4.7/src/server.c#L5746-L5775) · [Linux THP](https://docs.kernel.org/admin-guide/mm/transhuge.html#process-thp-controls) · [THP 样本](results/executor-01/verification.txt)

## 局限

结果适用于当地 Docker Desktop VM、固定 Redis 版本、128 MiB 合成数据和预定轨迹。200 µs 逐键测试延时用于保障两秒写窗，实测 RDB 任务完成约 33–34 秒。生产应用的后台耗时、写入覆盖、大页分配与文件缓存受实际工作负载、分配器和宿主机设置影响。这个实验只有两对 THP 样本，未测置信区间、峰值延迟、逐页事件或文件恢复特性。[Redis RDB 逐键测试延时](https://github.com/redis/redis/blob/7.4.7/src/rdb.c#L1132-L1140) · [实测任务耗时](results/executor-01/verification.txt)

## 面试要点

- **写入量一样，为什么 COW 有差异？** 父子进程共享页时，集中更新可以反复修改已复制的页，分散更新更容易覆盖尚未复制的页。本题相同写量的分散与集中最终 COW 相差约 15.4 MiB。[覆盖对照](results/executor-01/verification.txt)
- **没有业务写入时，后台保存的 COW 会归零吗？** 进程自身也会触发私有页变化。两轮零业务写入都确认 `SETRANGE` 为零，子进程私有脏页估计仍约 1.4 MiB。[零写入记录](results/executor-01/fresh.txt)
- **切换 THP 后怎么确认干预生效？** 同时读取 `THP_enabled` 和保存前 `AnonHugePages`。本题允许臂保存前多 166 MiB 大页，最终 COW 两轮仅高 188 KiB、108 KiB。结合 cgroup 匿名内存和文件缓存分量分析内存预算。[THP 配对](results/executor-01/verification.txt)

## 独立交接

实施者 `redis-05-executor`，实施批次 `executor-01`。独立审核可在专用空闲时段用 [record.py](record.py) 采集新批次并按 [design.md](design.md) 复算两轮。两份正式原始记录保留完整单调时钟批次、子任务探针和配对结果。[首轮](results/executor-01/fresh.txt) · [复位轮](results/executor-01/after-reset.txt)
