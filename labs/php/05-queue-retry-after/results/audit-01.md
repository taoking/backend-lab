# PHP 05 · Laravel Redis 队列预约超时独立审核

审核员 `php-05-auditor`，2026-12-10。受审版本 `e939e75ba365daa007b0a63d349765afe8ae0c8d`，分支 `lab/php-05-queue-retry-after`。复跑批次 `auditor-01`。

decision PASS

## 独立复跑

2026-12-10 12:39–12:41 UTC，从空的 `lab-php` 项目执行 `./run.sh up → seed → run → down`，各命令退出 0。PHP 8.4.28 CLI 启用了 `pcntl`，Laravel 13.46.0、Predis 3.8.0、Redis 8.8.1。运行在 Docker Desktop ARM64 Linux VM。PHP 容器为 2 CPU / 512 MiB，Redis 为 1 CPU / 128 MiB。Redis DB 0 从 0 键开始，`/data` 为 tmpfs，AOF 关闭，RDB 保存规则为空。内部网络未发布宿主端口。采样前、启动后与采样结束均查看了宿主负载及运行容器，采样窗口内只看到本题两个容器，宿主 1 分钟 load average 为 2.46–2.52。三批结果均满足预注册时序，本题用状态关系和计数判定。[原始复跑](auditor-01/replay.txt) · [环境与负载](auditor-01/environment.txt)

| 标识 | 实施首跑与复位 | 审核新实例 |
| --- | --- | --- |
| PHP 容器 ID 前缀 | `3be9b312b8bb` | `9bf28c6ce769` |
| Redis 容器 ID 前缀 | `152d84a96114` | `b9389720949f` |
| Redis `run_id` | `4d3967f0e0d51a79b3c85d197dba98e146e97f9f` | `17b680ae161344f782a2dffa0ad4b6bf43ccda04` |

环境取证首次使用同一个 Docker 模板查询两容器的 `Tmpfs`，Redis 行成功返回，PHP 因省略该字段使命令退出 1。对同一批仍运行的实例去掉可选字段重查，两个完整 ID、CPU、内存及端口映射均已归档。Redis tmpfs 由首次返回行核对。派生 PHP 镜像 ID 随本次构建变化，锁定的基础镜像和实测依赖版本相同。日志换行与行尾空白已规范化，保留原始命令、输出和退出码。[审核环境](auditor-01/environment.txt) · [实施环境](executor-05/environment.txt)

## 教学有效性（L2）

审核独立解析三批原始 JSON，按队列、PID、轮询编号和 `seq` 配对，直接使用预约成员的 Unix 秒分值与事件的 Unix 微秒计算到期差，用单调时间计算执行重叠和放行误差。六臂均为一次入队、初始 `attempts=0` 和待取数 1。每次 `JobProcessing` 实读 `ZRANGE` / `ZSCORE`，预约 UUID 与当前执行一致，尝试编号吻合，分值减去本臂 `retry_after` 等于该次领取所在的 Unix 秒区间。两臂在 A 已进入 `handle`、放行前且到期前都观察到完整的 B 空轮询，说明 B 可取任务，且到期前始终未提前取得 A 的预约。[订阅代码](../app/QueueObservation.php#L26-L69) · [独立复算](auditor-01/recompute.txt)

| 批次 | A 活跃且预约到期前的 B 空轮询（短 / 长） | 短组 B 领取距到期 | 短组 B 完成距 A 放行 | 长组 A 完成距到期 | 长组 B 空轮询完成距到期 | 末态写入（短 / 长） |
| --- | --- | --- | --- | --- | --- | --- |
| 实施首跑 | 3 / 8 | 晚 0.985 秒 | 早 4.923 秒 | 早 11.959 秒 | 晚 0.236 秒 | 2 / 1 |
| 实施复位 | 3 / 8 | 晚 0.876 秒 | 早 4.904 秒 | 早 11.075 秒 | 晚 0.042 秒 | 2 / 1 |
| 独立复跑 | 3 / 8 | 晚 0.207 秒 | 早 4.909 秒 | 早 11.694 秒 | 晚 0.498 秒 | 2 / 1 |

- **短预约。** 审核批次 UUID 为 `78f7c0a7-221e-4bb1-a890-e76ba6b12213`。A（PID 39）领取尝试 1，分值 `1796906399`，见 `seq=5`。B（PID 42）第 4 次轮询在该分值到期后开始，领取同一 UUID 的尝试 2，分值 `1796906402`，见 `seq=15–16`。B 的整个 `handle` 区间（`seq=17–19`）落在 A 的活跃区间内，B 写入返回 1，随后正常完成（`seq=18,20`）。控制器到点放行（`seq=31`），A 写入返回 2 并正常完成（`seq=33,35`）。两个 PID 的处理重叠解释了同一次入队的两次写入。[短组原始事件](auditor-01/replay.txt#L100)
- **长预约。** 审核批次 UUID 为 `41922885-016b-4b55-a8a9-93015c795591`。A（PID 45）领取尝试 1，分值 `1796906424`，见 `seq=5`。B（PID 48）第 1–8 次轮询在 A 活跃时空返（`seq=9–24`）。A 正常完成时 `ZCARD=0`（`seq=29`），早于原始预约到期；B 第 21 次轮询的开始与空返均晚于原始分值（`seq=80–81`）。B 全程无领取，A 只写一次。[长组原始事件](auditor-01/replay.txt#L146)
- **证伪与证据不足。** 在输入、worker 活跃与时间窗口成立时，若短组在到期后且放行前持续完成轮询却没有重新领取，或长组在 A 完成前出现同 UUID 的第二次领取，应复核原假设。缺 UUID、分值、关键轮询、正常完成或有效放行则证据不足。六臂均观测到正常结束且队列、预约、延时与通知键的项目计数为零。实际内部信号在两组明确分离，达到 L2 教学门禁。[预注册判据](../design.md#内部证据与判据) · [独立复算](auditor-01/recompute.txt)

## 源码、控制条件与范围

- 实验通过 Symfony Process 启动真正的 `php artisan queue:work redis`。审核把启动 PID 匹配到 Laravel `WorkerStarting` 的 PID，核对两角色与两臂的实效参数 `--timeout=15 --tries=2 --sleep=1`、`block_for=null`、Redis/Predis 驱动及 `job_timeout=null`。每臂同类任务只写同一个合成业务计数器，独立队列名和 UUID 隔离初始状态。任务处理条件只调 `retry_after`。长组在任务完成后额外观测 B 穿过 20 秒分值，这个差异属于收尾观测，发生在共同的任务执行和放行窗口之后。[控制器](../experiment.php#L43-L79) · [实际参数](auditor-01/replay.txt)
- A 的放行目标直接取其 `job_start.mono_ns + 8_000_000_000`。观察到 A 开始才启动 B，从计算目标到定时放行期间无 B 结果分支，随后才等待 A 完成及长组的到期后观察。信号与日志由同一 Redis 事务发布。审核两臂均约 8.004 秒发出信号，较各自目标迟约 4.2 毫秒，落在实现的 250 毫秒误差阈值内。六臂都核对了目标、信号、A 看到信号、写入及完成的顺序。[放行路径](../experiment.php#L130-L160) · [事务代码](../app/Trace.php#L17-L24) · [独立复算](auditor-01/recompute.txt)
- 审阅运行镜像内的 Laravel 13.46.0 代码。框架在 `RedisQueue::pop()` 先按当前 Unix 秒选择到期成员并迁回待取队列。弹出 Lua 把 `attempts` 加 1，再以 `availableAt(retry_after)` 为分值写入真实预约 ZSET。正常分支中，任务返回后由 `CallQueuedHandler` 删除本次领取的预约成员，再由 worker 发出 `JobProcessed`；短组中 B 删除对应尝试 2 的预约时，A 持有的尝试 1 早已到期并迁回。两组的框架事件和 ZSET 读数足以区分该机制，Lua 中间步骤依据锁定源码解释。本次未采集逐条 Redis 命令轨迹。[RedisQueue](https://github.com/laravel/framework/blob/v13.46.0/src/Illuminate/Queue/RedisQueue.php#L528-L625) · [Lua](https://github.com/laravel/framework/blob/v13.46.0/src/Illuminate/Queue/LuaScripts.php#L98-L174) · [任务完成](https://github.com/laravel/framework/blob/v13.46.0/src/Illuminate/Queue/CallQueuedHandler.php#L80-L98)
- `--timeout` 走独立进程的 `SIGALRM` 路径。这里实测到 A 在短组预约到期后仍能正常执行。工程排查可对齐同 UUID 两次执行、预约分值、进程处理窗口以及 worker 超时配置；Laravel 建议将 worker 超时设为比 `retry_after` 短数秒。当前结论限于锁定版本、一个 Redis 实例、每臂一条任务、两个 worker 和正常处理。两组顺序固定，秒级分值量化、轮询与调度会影响时点。故障、崩溃、幂等、其他后端和生产负载需分别验证。[超时实现](https://github.com/laravel/framework/blob/v13.46.0/src/Illuminate/Queue/Worker.php#L319-L395) · [Laravel 队列文档](https://github.com/laravel/docs/blob/13.x/queues.md#job-expirations-and-timeouts)

## 复位、偏差与清理

- `reset` 在与 `run` /`seed` 相同的进程互斥锁下执行 `FLUSHDB`，Redis DB 0 由本题独占。实施方的终版实录显示键数 7 → 0，两个容器完整 ID 与首跑一致，重新入队后队列名与 UUID 均改变，两臂状态关系复现。依照预注册口径，审核从新实例复跑一轮，采用静态审查与实施原始输出核对复位。[复位逻辑](../experiment.php#L258-L295) · [实施复位实录](executor-05/after-reset.txt)
- 实施历史保留了三个失败预检。Predis 3.2.0 被 Composer 默认策略拒绝，正式两臂统一改为 3.8.0。Artisan 曾因启动注册缺失退出 255，当前通过 `withExceptions()` 显式注册并复跑。CLI 参数在 `WorkerOptions` 表现为字符串，早期校验误判，在当前数值比较中已修正。终版加验 `JobProcessed` 时的预约计数及到期前空轮询发生于 A 活跃期。独立复跑中没有重现这些阻断，原始记录保留 CLI 值的实际类型。[依赖失败](executor-01/failure.txt) · [Artisan 启动失败](executor-02/failure.txt) · [类型检查失败](executor-03/failure.txt) · [正式复跑](auditor-01/replay.txt)
- 审核两臂共四个 worker 退出 0，`docker top` 只见容器 init 和保活进程。`down --volumes` 后按 Compose 项目标签查询容器、网络及卷均为空，端口段无监听，实验目录无 PID 文件和 socket。实施方清理记录同样为空。[审核进程与清理](auditor-01/environment.txt) · [清理日志](auditor-01/cleanup.txt) · [实施清理](executor-05/cleanup.txt)

## 11 项门禁

| 项 | 审核证据 |
| --- | --- |
| 1 · 选题确认与假设 | `CONFIRMED` 事件及运行前设计，明确验证 Redis 预约到期与同一任务重叠，短 / 长假设可证伪。 |
| 2 · 环境与版本 | 固定镜像摘要、Composer lock、独立容器和 Redis 实例标识、实际运行版本及资源上限。 |
| 3 · 清晰实现与命令 | README 五步入口可直接执行，职责分别落在控制、事件订阅、任务与事件记录，正式复跑通过。 |
| 4 · 事前预期 | 预注册短 / 长组时间关系、计数、反证和失效条件。 |
| 5 · 真实原始证据 | 终版实施首跑、同实例复位与独立复跑均保留命令、原始 JSON、worker 标准输出和退出码。 |
| 6 · 机制证据与教学有效性 | 预约 ZSET 的 UUID、尝试与实测分值和两个 PID 的时序解释写入 2 / 1，达到 L2。 |
| 7 · 变量控制 | 两组共享环境、worker 参数和 8 秒放行路径，唯一处理参数差异为 3 / 20 秒预约。 |
| 8 · 局限与版本边界 | 固定版本下的正常处理和确定性状态关系，说明调度、秒粒度、未测试的故障及幂等路径。 |
| 9 · 静态代码与原理审查 | 核验 Laravel 的真实弹出、到期迁移、删除预约与进程超时路径，审核代码未改动实验实现。 |
| 10 · 干净环境独立复跑 | 全新容器和 Redis 进程，归档运行前后状态，六臂复算一致，审核项目资源清理完毕。 |
| 11 · 工程迁移与面试要点 | 排障时关联 UUID、尝试编号、两次处理区间和预约分值，解释 `retry_after` 与 `--timeout` 的独立作用。 |

## 验证命令

- `./run.sh up`、`./run.sh seed`、`./run.sh run`、`./run.sh down` 均退出 0。独立 Python 复算验证 3 批共 6 臂。[原始复跑](auditor-01/replay.txt) · [清理](auditor-01/cleanup.txt) · [复算](auditor-01/recompute.txt)
- `python3 scripts/lab.py`、`python3 scripts/lab.py --base 27f7fc5`、`python3 scripts/lab.py --base e939e75` 均退出 0，显示 PHP 05 为 `AUDITED`，原 34 题保持已签收。
- `python3 -m unittest discover -s scripts -p 'test_*.py' -v` 通过 10 项，`git diff --check` 和 `git diff --cached --check` 均通过。
