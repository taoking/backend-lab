# Redis · 03 持久化、Fork 与写时复制

本实验分别运行 `BGSAVE` 和 `BGREWRITEAOF`。比较数据规模与 Fork 暂停、相同写入量下的 COW 差异，并观察两种持久化路径能恢复到哪一次写入。[预注册设计](design.md)

## 环境配置

[Compose](compose.yaml) 锁定 Redis 7.4.7 Alpine 与 Python 3.12.12 Alpine 的镜像摘要。各 Redis 服务限制 2 CPU、768 MiB，客户端限制 2 CPU、256 MiB。项目 `lab-redis` 内的两个 Redis 服务串行采样，客户端走私有网络。宿主机只在本地发布 RDB 的 13479 和 AOF 的 13480。两者各用工作树 `.lab-data/redis-03/` 中的子目录。

RDB 关闭自动快照和 AOF，只使用手工 `BGSAVE`。AOF 使用 `everysec`、关闭定时重写，手工 `BGREWRITEAOF` 产出 RDB 格式基底和增量 AOF。运行入口检查项目资源的归属和数据目录标记，启动后以实际 Python 客户端执行 `PING`。[版本配置](https://github.com/redis/redis/blob/7.4.7/redis.conf)

## 测试代码

[bench.py](bench.py) 通过标准库实现当前实验所需的 RESP2 命令。播种用固定种子生成 4 KiB 值，批量写入等长键，抽检长度、raw 编码及无 TTL。Fork 比较 4,096 键和 32,768 键各三次，使用独立连接按 4 ms 周期发 `PING`。原始时序由计划、实际发送和应答时间组成，超出自身周期的计划记为漏发。

COW 比较以 20 次等长 `SETRANGE` 为一组，每 10 ms 发出一组，计划 2 秒、4,000 次。集中组循环写 32 个键，分散组写 4,000 个不同键。两组都启用 Redis 7.4.7 的逐键保存测试延时 200 µs。写入窗口两个端点都验证子任务在运行，且期间 Fork 计数保持一致。[Redis 保存延时](https://github.com/redis/redis/blob/7.4.7/src/rdb.c#L1132-L1140)

[sample-memory.sh](sample-memory.sh) 从受测服务的 Linux cgroup 读取 `memory.current` 和 `memory.stat`，每 50 ms 左右采样。采样器在受测服务内写文件。等 Redis 与 cgroup 两路采集文件都关闭，再用 Linux 启动时间对齐各臂边界，保留容器总内存、anon 和 file。恢复验证在 Fork 前后写入两个标记，AOF 的后一笔在同一连接执行 `WAITAOF`。检查持久化文件并执行正常重启，记录不同的 `run_id` 和实际恢复的值。[WAITAOF](https://redis.io/docs/latest/commands/waitaof/)

## 运行命令

在实验目录串行执行。两轮正式采样前核对本项目、端口及同机负载。

```sh
./run.sh up
./run.sh status
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

`run` 结尾为恢复验证重启两台服务。`reset` 清空恢复后的实例，记录 `DBSIZE` 和两端的 `run_id`。`down` 停止本题 Compose 资源，移除本题专用数据目录。正文所引采样均为同机 Docker，性能绝对值受文件系统、页大小和调度影响。

## 预期现象

- 数据规模上升可能增加页表复制成本，使自然 Fork 用时变长。客户端尾延迟以探针实测为准。
- 写入量和窗口固定时，分散写触及更多页面，可能使 COW 内存更高。
- 正常重启后，RDB 应恢复 Fork 前标记。AOF 成功重写及 `WAITAOF` 确认后，应恢复前后两个标记。

## 真实运行结果

2026-12-01 在 Docker 29.4.2、Compose v5.1.3、Linux aarch64 上完成首轮和复位轮。Linux 基本页为 4 KiB，THP 模式为 `always`，记录的 PMD 大页为 2 MiB。`/data` 的挂载类型为 `fakeowner`，内存取自 cgroup v2。两份输入和实例状态均按日志保留。[环境记录](results/executor-04/environment.txt)

### 自然 Fork

| 模式 | 轮次 | 键数 | 三次 Fork 耗时 µs | 中位数 µs | 触发至观察空闲 ms |
| --- | --- | ---: | --- | ---: | --- |
| RDB | 首轮 | 4,096 | 739, 1070, 641 | 739 | 223.102–286.948 |
| RDB | 首轮 | 32,768 | 2471, 2265, 3668 | 2471 | 1433.546–1460.838 |
| AOF | 首轮 | 4,096 | 609, 934, 1403 | 934 | 246.109–306.646 |
| AOF | 首轮 | 32,768 | 4491, 1915, 2743 | 2743 | 1342.284–1452.528 |
| RDB | 复位 | 4,096 | 949, 925, 824 | 925 | 218.455–287.466 |
| RDB | 复位 | 32,768 | 2961, 4148, 2998 | 2998 | 1355.731–1443.382 |
| AOF | 复位 | 4,096 | 959, 855, 1039 | 959 | 274.783–334.652 |
| AOF | 复位 | 32,768 | 3385, 3070, 2977 | 3070 | 1430.195–1535.704 |

客户端 PING 按触发点前后各一秒统计。P99 为每次试验先求分位数，表中再取三次的最小值和最大值。漏发数是三次前后窗口的合计。

| 模式 | 轮次 | 键数 | 前窗 RTT P99 µs | 后窗 RTT P99 µs | 漏发 |
| --- | --- | ---: | --- | --- | ---: |
| RDB | 首轮 | 4,096 | 415.4–583.5 | 299.2–433.0 | 0 |
| RDB | 首轮 | 32,768 | 436.8–467.6 | 229.5–284.3 | 0 |
| AOF | 首轮 | 4,096 | 485.1–600.7 | 346.9–450.0 | 0 |
| AOF | 首轮 | 32,768 | 386.3–530.9 | 206.7–788.4 | 0 |
| RDB | 复位 | 4,096 | 442.8–977.8 | 297.9–1312.8 | 3 |
| RDB | 复位 | 32,768 | 285.8–621.4 | 210.6–258.9 | 0 |
| AOF | 复位 | 4,096 | 432.6–477.0 | 484.0–692.8 | 0 |
| AOF | 复位 | 32,768 | 462.8–511.0 | 215.3–759.4 | 0 |

### 写时复制

每轮每种模式都验证子任务覆盖完整 2 秒写入窗口。下表内存值单位为 MiB。Redis COW 列为任务结束后保留的估计峰值。容器三组读数各按 Fork 前基线和运行期间采样峰值列出。

| 模式 | 轮次 | 写入分布 | 窗内成功写入 / 唯一键 | Redis COW | 容器总内存 | anon | file |
| --- | --- | --- | --- | ---: | --- | --- | --- |
| RDB | 首轮 | 集中 | 4,000 / 32 | 1.78 | 174.76 / 180.78 | 171.36 / 172.97 | 0.00 / 4.01 |
| RDB | 首轮 | 分散 | 3,980 / 3,980 | 17.17 | 174.48 / 196.38 | 171.41 / 188.59 | 0.02 / 4.01 |
| AOF | 首轮 | 集中 | 4,000 / 32 | 1.83 | 304.61 / 227.55 | 172.25 / 174.07 | 129.38 / 50.44 |
| AOF | 首轮 | 分散 | 4,000 / 4,000 | 17.37 | 305.00 / 197.22 | 172.30 / 189.70 | 129.40 / 4.03 |
| RDB | 复位 | 集中 | 4,000 / 32 | 1.80 | 174.59 / 181.52 | 171.55 / 173.25 | 0.00 / 3.99 |
| RDB | 复位 | 分散 | 4,000 / 4,000 | 17.20 | 175.08 / 196.55 | 171.66 / 188.87 | 0.02 / 4.03 |
| AOF | 复位 | 集中 | 4,000 / 32 | 1.84 | 304.66 / 181.90 | 172.30 / 174.12 | 129.38 / 4.00 |
| AOF | 复位 | 分散 | 4,000 / 4,000 | 17.42 | 304.73 / 197.14 | 172.29 / 189.77 | 129.40 / 4.04 |

### 重启恢复

| 模式 | 轮次 | 前置标记 | 后置标记 | 重启前 WAITAOF | 重启后键数 |
| --- | --- | --- | --- | --- | ---: |
| RDB | 首轮 | `before-fork` | 缺失 | — | 4,097 |
| AOF | 首轮 | `before-fork` | `after-fork` | `[1, 0]` | 4,098 |
| RDB | 复位 | `before-fork` | 缺失 | — | 4,097 |
| AOF | 复位 | `before-fork` | `after-fork` | `[1, 0]` | 4,098 |

两轮均在重启前看到了两个标记。两次 RDB 重启前后的 `dump.rdb` 清单、大小与 SHA-256 相同。AOF 重启后从 manifest 所列的 `.base.rdb` 和 `.incr.aof` 恢复。每种模式恢复前后的 `run_id` 不同，之后的 `reset` 保留刚恢复的进程且清空 DB0。[首轮](results/executor-04/fresh.txt) · [复位轮](results/executor-04/after-reset.txt) · [逐项校验](results/executor-04/verification.txt)

## 原理分析

- 四组模式内比较中，数据规模增至 128 MiB 后，Fork 中位数均从 739–959 µs 增至 2,471–3,070 µs。客户端一秒窗的 P99 有升有降。一次低毫秒级停顿在统计窗口内只覆盖少数探针，读原始时序时也看最大 RTT 和漏发。[逐项核验](results/executor-04/verification.txt)
- 集中写的 Redis COW 估计峰值为 1.78–1.84 MiB，分散写为 17.17–17.42 MiB。首轮 RDB 分散臂漏发一个 20 请求的计划批次，完成 3,980 次，组间相差 0.5%，在设计容忍范围内。容器 anon 分量随分散组增加约 17 MiB，AOF 的 Fork 前 file 分量约 129 MiB，保存期间被回收，因而部分运行中的总内存采样峰值低于 Fork 前基线。[内存与写入核对](results/executor-04/verification.txt)

- Redis 在父进程返回 Fork 后计算 `latest_fork_usec`。探针 RTT 还受到客户端调度、网络、事件循环与正在执行的后台保存影响。两者按相同触发点联读。子任务总耗时使用从触发到首次观察到空闲的口径，包含轮询间隔。[Fork 计时实现](https://github.com/redis/redis/blob/7.4.7/src/server.c#L5991-L6022) · [测量时序](results/executor-04/fresh.txt)
- Redis 用子进程的 `Private_Dirty` 采样估计 COW，`rdb_last_cow_size` 和 `aof_last_cow_size` 记录任务的观测峰值。分散写可能触达更多页，键数只用于控制覆盖范围，键到页的对应取决于分配布局。容器总内存还包含文件缓存与其他内存，结合 anon/file 分量观察。[子进程采样](https://github.com/redis/redis/blob/7.4.7/src/childinfo.c#L42-L101) · [Private_Dirty 实现](https://github.com/redis/redis/blob/7.4.7/src/zmalloc.c#L814-L872) · [COW 样本](results/executor-04/after-reset.txt)
- RDB 文件来自 Fork 时点的视图。AOF 重写生成基底文件，同时继续向增量 AOF 记录更新。文件清单把重写后的 `.base.rdb`、`.incr.aof` 与 manifest 对上，恢复断言核对同一套文件的可用性。[Redis 持久化机制](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/) · [恢复与文件证据](results/executor-04/fresh.txt)

两组 COW 实验使用逐键测试延时来固定有效重叠。生产迁移时可按相近数据集、页大小、写入速率和实际后台耗时重新测量。恢复结论来自有序重启和显式 AOF 同步确认。故障断电、文件系统耐久性和 fsync 策略对比各需独立验证。

## 面试要点

- **为什么后台持久化仍可能使请求变慢？** 触发命令先由父进程 Fork，再交给子进程写文件。Fork 停顿、客户端尾延迟和后台总时长可从三组独立指标判断。[自然 Fork](results/executor-04/fresh.txt)
- **写入总字节数相同，为什么 COW 内存可能不同？** 更新分散在更多键上时，可能触及更多共享页面。本题固定 4,000 次写入，对照 32 键与 4,000 键。[COW 对照](results/executor-04/after-reset.txt)
- **AOF 重写时收到的新写入如何恢复？** 通过增量 AOF 保留。这个版本使用 manifest 指定基底与增量文件，本题用两个标记和有序重启验证。[恢复结果](results/executor-04/after-reset.txt)

容易混淆的两个量是 Redis 子进程报告的 COW 峰值和容器总内存峰值。容器 anon 与 file 分量有各自的基线和峰值。[内存采样](results/executor-04/fresh.txt)

## 独立交接

实施者为 `redis-03-executor`。正式批次包含完整首轮、复位轮与清理。实时事件共 82 条，运行容器快照共 176 次，在采样窗口内只记录到本 Redis 项目。结束后本项目的容器、网络、卷和数据目录均已释放，13479 和 13480 无监听。[实时事件](results/executor-04/docker-events.txt) · [快照](results/executor-04/docker-ps.txt) · [清理](results/executor-04/cleanup.txt)

前序批次依次归档了 COW 观察超时、活动采样文件读不到完整窗口、两轮通过技术判据但与 MySQL 短时重叠的情况。独立审核会话接手本版复跑。[首批中断](results/executor-01/diagnosis.md) · [采样对齐](results/executor-02/diagnosis.md) · [同机重叠](results/executor-03/diagnosis.md)
