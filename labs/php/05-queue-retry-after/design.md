# 05 Laravel 队列预约超时与重复执行 · 运行前设计

用户指定推进原立项单中的 PHP 05。验证 Redis 队列的预约在第一个 worker 仍执行任务时到期，第二个 worker 是否会领取同一任务，以及这会产生几次业务写入。实验深度为 L2，结合 Redis 预约成员和到期分值、真实 Laravel worker 生命周期与合成业务计数验证机制。

## 固定环境与最小对照

- PHP 8.4.28 CLI（`pcntl` 已启用）、Laravel 13.46.0、Predis 3.8.0、Redis 8.8.1。PHP 使用 `php:8.4.28-fpm-bookworm@sha256:e4b1eec29a5be22428aa93fb43da75a0e39006e403da0c3e93631dde92f067df`，Redis 使用 `redis:8.8.1-alpine@sha256:8096655e437712b07503796fb64d81359256cfcff0ab29d95a7da72863786efb`。提交 Composer lock，并在实跑归档镜像、框架版本、扩展及资源限制。
- Compose 项目为 `lab-php`。PHP 容器上限 2 CPU、512 MiB，Redis 上限 1 CPU、128 MiB，无宿主端口。关闭 Redis AOF 与 RDB 持久化，数据仅在本题容器中存在。每臂使用新的空队列名字空间，同一任务只入队一次。仅清理本题资源。
- 每臂使用两个真实 `queue:work redis` 进程 A、B，固定 `--timeout=15 --tries=2 --sleep=1`，Redis 队列 `block_for=null`，任务无独立超时值、无显式重投与额外重试，唯一自变量是 `retry_after`。短预约组 3 秒，长预约组 20 秒。
- A 先领任务并在处理函数内等待释放信号，两臂都在 A 进入处理函数约 8 秒后由控制器发出同样的释放信号，释放条件只由 A 的开始时间决定。B 在确认 A 进入处理函数后启动并持续轮询，两臂都要求 B 在首次预约到期前完成至少一次空轮询。任何拿到尝试编号 2 的进程立即执行与 A 相同的合成业务写入，即对本臂计数器 `INCR` 一次。本实验的写入没有去重。

首次依赖预检中，Composer 的默认安全检查拦截了 Predis 3.2.0。正式运行前，两臂统一锁定通过默认依赖解析与安全检查的 Predis 3.8.0，沿用原自变量、运行步骤和判据。[Predis 版本](https://packagist.org/packages/predis/predis)

## 内部证据与判据

Laravel 的 Redis 驱动弹出任务时将递增尝试次数的任务写入 `:reserved` 有序集合，分值为预约到期的 Unix 秒。worker 每次尝试取任务前，会将到期的预约迁回待取队列。预约到期不会终止原进程。Laravel 的 worker 超时由另一条信号路径处理。

归档入队次数与任务 UUID、worker PID 和角色、有效队列配置、处理尝试编号、任务开始、释放、业务写入、结束与 `JobProcessed`，并记录 B 的轮询证据。每次领取后记录 `:reserved` 中对应 UUID、尝试编号及到期分值，记录收尾的待取、预约、延时状态和计数。通过同一时钟的事件数据或共享 Redis 事件序列对齐先后，以 wall clock Unix 秒对齐预约分值。必要时补取 Redis 命令轨迹，区分任务迁回后立即被重新取走与根本未迁回。

| 对照 | 预期的内部状态和业务结果 |
| --- | --- |
| 短预约 3 秒 | A 持有尝试 1，B 在该预约到期后领到相同 UUID 的尝试 2，并在 A 的释放信号前开始并完成业务写入。记录尝试 1、2 的预约身份和分值，最终两个 worker 各完成一次，计数为 2。 |
| 长预约 20 秒 | A 活跃期间 B 轮询但取不到任务，A 在预约到期前完成并清掉预约。B 在原预约到期后仍完成一次空轮询，最终只有 A 处理并写入一次，计数为 1。 |

在两组均只入队一次、两 worker 有效启动、确证预约时序且 A 正常完成的前提下，若短组在首个预约到期后、A 释放前有完成的 B 轮询却没有重新领取，或长组在 A 完成并清除预约前出现同 UUID 的第二次领取，原假设受反证，保留日志并检查迁移与领取路径。若只看到计数差异而缺 UUID、尝试编号或预约信息，或出现 worker 超时、异常退出、没有观测到 B 在关键窗口轮询、业务写入失败、释放明显偏离预定时点，则该臂证据不足，保留原数据并重跑。耗时只用于确认因果窗口。

## 复跑与适用范围

实施者在空环境首跑两臂，并用 `reset → seed → run` 重跑两臂。审核员从干净 Compose 项目独立完成一次 `up → seed → run → down`，审阅复位证据，按 Redis 和 worker 原始记录独立核算 UUID、尝试序号、重叠和计数。两轮实施及一轮审核应复现相同的状态关系，PID、绝对时间和轮询次数可以变化。记录背景负载、环境和清理结果，无性能采样。

结论限于固定版本的 Laravel Redis 驱动、两个 worker 与正常处理分支。任务幂等、异常后的重新领取、进程崩溃和多种队列后端需要各自验证。[Laravel 13 队列文档](https://github.com/laravel/docs/blob/13.x/queues.md#job-expirations-and-timeouts) · [RedisQueue](https://github.com/laravel/framework/blob/v13.46.0/src/Illuminate/Queue/RedisQueue.php#L528-L598) · [预约与迁移 Lua](https://github.com/laravel/framework/blob/v13.46.0/src/Illuminate/Queue/LuaScripts.php#L98-L174) · [worker 超时](https://github.com/laravel/framework/blob/v13.46.0/src/Illuminate/Queue/Worker.php#L350-L395)
