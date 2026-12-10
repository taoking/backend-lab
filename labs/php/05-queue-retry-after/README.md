# PHP · 05 Laravel 队列预约超时与重复执行

Laravel 的 Redis 队列会在 worker 取任务时重新排入已到期的预约。首跑中，短预约下 B 和 A 对同一个 UUID 各执行一次 `INCR`，合计 `1 + 1 = 2`。长预约下 A 在到期前完成，只有一次 `INCR`。[首跑原始输出](results/executor-05/fresh.txt)

[运行前设计](design.md)明确了 3 秒与 20 秒的单变量对照。本实验用 Redis 预约 ZSET、Laravel worker 事件和业务写入计数验证任务重叠，深度为 L2。

## 环境配置

- 实测为 Docker Desktop Linux arm64、PHP 8.4.28 CLI（含 `pcntl`）、Laravel 13.46.0、Predis 3.8.0、Redis 8.8.1。[运行环境](results/executor-05/environment.txt)
- Compose 项目为 `lab-php`，PHP 上限 2 CPU 和 512 MiB，Redis 上限 1 CPU 和 128 MiB。两个容器在内部网络通信，无宿主端口。Redis 在独占的容器 DB 0 运行，关闭 AOF、RDB，数据目录为 tmpfs。[Compose 编排](compose.yaml)
- `up` 使用应用同一条 Laravel Predis 连接执行 `PING`，收到 `PONG` 后返回。镜像及 Composer 依赖锁定在 [Dockerfile](Dockerfile) 和 [composer.lock](composer.lock)。
- 初始预检的 Predis 3.2.0 被 Composer 默认安全策略拒绝。实跑前按设计更新，两臂统一锁定通过标准检查的 3.8.0。[失败预检](results/executor-01/fresh.txt) · [正式依赖检查](results/executor-02/dependencies.txt)

## 测试代码

- [控制器](experiment.php)在 `seed` 为两个新的队列各推送一条相同类型的任务，记录入队 UUID、尝试字段 0 和待取数 1。两个队列都是隔离的初始状态。
- `run` 在每个队列先启动 Artisan worker A，观察到 A 进入 [handle](app/IncrementJob.php) 后再启动 B。两进程均设 `--timeout=15 --tries=2 --sleep=1`，使用 `block_for=null`。A 的放行时刻写为其 `job_start` 的单调时间加 8 秒，控制器到点通过 Redis 事务写入信号和日志。尝试 1 等待该信号，尝试 2 立即写入同一个计数器。
- [事件订阅](app/QueueObservation.php)记录真实 worker PID 和有效配置。用 `JobPopping` 记录取任务开始，`JobProcessing` 记录领取以及 Redis `ZRANGE`、`ZSCORE` 读到的预约，`WorkerIdle` 记录 `getNextJob` 返回空。用 `JobProcessed` 观察正常完成，并查询此时的预约成员数。事件通过 [Trace](app/Trace.php) 写入同一个 Redis 列表。
- 每个事件都有单调纳秒 `mono_ns`、Unix 微秒 `epoch_us` 和 Redis 列表顺序 `seq`。放行和活动区间按单调时间核对。预约分值是 Unix 秒，将它乘以 1,000,000 后和事件的 `epoch_us` 对齐。

## 运行命令

需要 Docker 与 Docker Compose。在仓库根目录执行以下命令。两轮均运行短、长两个队列。`run` 把事件、进程输出和末态写到标准输出。复位清空本实验独占 Redis 的 DB 0，保留两个服务实例。正式日志保存在 `results/` 下。

```sh
cd labs/php/05-queue-retry-after
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

## 预期现象

| 对照 | 内部观测 | 预期业务计数 |
| --- | --- | --- |
| `retry_after=3` | B 在 A 的首个预约到期前完成一次空轮询，随后领取相同 UUID 的尝试 2。A 获得放行前，B 已写入并触发 `JobProcessed`。 | 2 |
| `retry_after=20` | B 在 A 活跃时完成空轮询。A 在原预约到期前完成，B 在原到期后发起并完成一次空轮询。 | 1 |

若短组在原预约到期至放行前确有完整的 B 空轮询，但 B 无法领取，应核查预约迁移。若长组在 A 完成之前出现同 UUID 的第二次领取，原假设受反证。缺少 UUID、预约分值、关键空轮询或有效放行窗口，或者出现超时、异常和写入失败时，保留日志作为证据不足的批次。[预注册判据](design.md#内部证据与判据)

## 真实运行结果

2026-12-10，终版首跑和同实例复位重跑均完成。表中相对到期时间以 A 首次预约的 Redis 分值为零点。放行时间从 A 进入 `handle` 开始计，正负时间由原始事件复算。[环境](results/executor-05/environment.txt) · [首跑](results/executor-05/fresh.txt) · [复位重跑](results/executor-05/after-reset.txt) · [读数复算](results/executor-05/recompute.txt)

| 轮次 | 预约 | A / B PID | A / B 预约分值（Unix 秒） | B 在 A 活跃且到期前完成的空轮询 | B 在到期后的观测 | A 开始至放行 | 写入数 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 首跑 | 3 秒 | 43 / 46 | 1796906185 / 1796906188 | 3 次 | +0.985 秒领取尝试 2，早于放行 4.923 秒完成 | 8.006 秒 | 2 |
| 首跑 | 20 秒 | 49 / 52 | 1796906211 / — | 8 次 | +0.236 秒完成空轮询 | 8.002 秒 | 1 |
| 复位重跑 | 3 秒 | 73 / 76 | 1796906214 / 1796906217 | 3 次 | +0.876 秒领取尝试 2，早于放行 4.904 秒完成 | 8.011 秒 | 2 |
| 复位重跑 | 20 秒 | 79 / 82 | 1796906239 / — | 8 次 | +0.042 秒完成空轮询 | 8.004 秒 | 1 |

- 首跑短组的一次入队和两次领取使用 UUID `bc31e58f-99e7-4287-aaa3-89bdbaadcd5c`。按原始 `seq`，A 领取为 5，B 领取为 16，B 写入和完成分别为 18、20，放行是 31，A 写入和完成为 33、35。[短组事件](results/executor-05/fresh.txt)
- 长组两轮分别在原预约到期前 11.959 秒、11.075 秒记录 A 的 `JobProcessed`，当时预约成员数已是 0。四个对照末尾的待取、预约、延时及通知队列均为空，两个 worker 均正常退出。[原始首跑](results/executor-05/fresh.txt) · [原始复位重跑](results/executor-05/after-reset.txt)
- `reset` 把 Redis 键数从 7 清到 0，两个容器 ID 一致。最后 `down` 后核对项目容器、网络、卷清单，均为空。[同实例复位](results/executor-05/after-reset.txt) · [资源清理](results/executor-05/cleanup.txt)
- 实施期间归档依赖解析、Artisan 启动和 WorkerOptions 类型校验的失败。终版加入了 `JobProcessed` 的预约计数，并要求 B 的到期前空轮询发生于 A 放行前。此前完整批次的原始空轮询也满足该时间关系。[依赖失败](results/executor-01/failure.txt) · [Artisan 启动失败](results/executor-02/failure.txt) · [校验失败](results/executor-03/failure.txt) · [前一完整批次复算](results/executor-04/recompute.txt)

## 原理分析

1. `RedisQueue::pop()` 先迁移预约截止时间已到的成员，再弹出待取任务。弹出脚本对成员的 `attempts` 加 1，以领取时的 Unix 秒加 `retry_after` 为分值写进 `:reserved`。[RedisQueue](https://github.com/laravel/framework/blob/v13.46.0/src/Illuminate/Queue/RedisQueue.php#L528-L606) · [预约与迁移脚本](https://github.com/laravel/framework/blob/v13.46.0/src/Illuminate/Queue/LuaScripts.php#L98-L174)
2. 短预约的分值先达到迁移条件，B 的轮询迁回并领取该 UUID，再以尝试 2 和新分值写入预约集合。A 仍在自己的 `handle` 内，两个任务处理区间因此重叠。B 的 `INCR` 返回 1，A 放行后的 `INCR` 返回 2。[短预约首跑](results/executor-05/fresh.txt)
3. 正常完成时，Laravel 删除本次领取对应的预约成员，再记录 `JobProcessed`。长预约里这一步在原分值到期之前发生，B 穿过到期点以后依然空轮询。[任务完成路径](https://github.com/laravel/framework/blob/v13.46.0/src/Illuminate/Queue/CallQueuedHandler.php#L80-L98) · [长预约首跑](results/executor-05/fresh.txt)

排查同 UUID 的重复业务写入时，可把预约分值、两次领取的尝试序号、处理区间和 worker 的 `--timeout` 放在一条时间线上。worker 超时由 `pcntl_alarm` 设置，Laravel 文档建议让 `--timeout` 比 `retry_after` 短数秒，为超时处理预留余量。[Laravel 队列文档](https://github.com/laravel/docs/blob/13.x/queues.md#job-expirations-and-timeouts) · [Worker 超时实现](https://github.com/laravel/framework/blob/v13.46.0/src/Illuminate/Queue/Worker.php#L319-L395)

## 局限

结论限于上述版本、一个独立 Redis 实例、每臂一条任务、两个 CLI worker 和正常处理分支。Redis Lua 内部转换由对应版本源码和两次连续的预约读数推导。轮询间隔、进程调度和 Unix 秒取整会改变具体领取时点。故障、进程崩溃、业务幂等、其他队列后端及生产负载的表现需要各自验证。

## 面试要点

**可以口述的结论**。Redis 队列把正在处理的任务放入预约 ZSET。预约到期后另一个 worker 可以重新领取，而第一个 worker 继续执行自身的处理流程，所以同一个 UUID 可能产生两次写入。[短预约首跑](results/executor-05/fresh.txt)

- **怎么确定重复的是同一个任务？** 对齐唯一一次入队的 UUID、两次 `JobProcessing` 的 UUID、预约成员里的尝试编号 1、2，再核对两个 PID 和 `INCR` 的返回值。[首跑](results/executor-05/fresh.txt)
- **长预约里 B 是否真的试过？** 对齐同一 PID 与轮询编号的 `JobPopping`、`WorkerIdle`，检查首次预约到期前后的两次完整空轮询。[复位重跑](results/executor-05/after-reset.txt)
- **容易说错的地方**。预约截止分值控制什么时候可迁回待取队列。进程能运行多久由 worker 的超时处理路径决定。短组 A 在初次预约过期后仍活跃，收到放行信号后完成。[短预约首跑](results/executor-05/fresh.txt)

## 独立交接

[PHP 方向任务计划](../plan.md)记录实施证据入口。按[实验流转](../../../governance/workflow.md)安排独立审核与最终签收。
