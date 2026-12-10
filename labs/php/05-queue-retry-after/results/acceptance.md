# PHP 05 · Laravel Redis 队列预约超时验收书

2026-12-10，统筹者 `php-05-coordinator` 根据立项 `338789f`、依赖修订 `8718b63`、终版实施 `e939e75` 和独立审核 `2891b0b` 签收。终版实施首跑、同实例复位和独立新实例复跑共六个对照。固定 worker 超时 15 秒和约 8 秒的首个任务放行时间，3 秒预约组每轮均写入两次，20 秒预约组每轮均写入一次。统筹者复算三批原始事件和 Redis 末态，结果与独立审核一致。[独立审核](audit-01.md) · [独立复算](auditor-01/recompute.txt)

decision PASS

| 门禁 | 核验结果 |
| --- | --- |
| 1 · 选题确认与假设 | 用户指定原立项单的 PHP 05。运行前明确验证预约先到期时同一任务能否被第二个 worker 领取并生成额外写入。[设计](../design.md) |
| 2 · 环境与版本 | ARM64 Linux、PHP 8.4.28 CLI、Laravel 13.46.0、Predis 3.8.0、Redis 8.8.1。镜像摘要和 Composer lock 已固定。Predis 3.2.0 被 Composer 拦截后，正式运行前将两组统一锁定为 3.8.0。[实施环境](executor-05/environment.txt) · [依赖预检](executor-01/failure.txt) · [审核环境](auditor-01/environment.txt) |
| 3 · 清晰实现与运行命令 | 五步入口可直接复跑。两个 worker 通过真实 Artisan 命令启动。就绪使用 Laravel Redis 连接探测，复位保留容器并清除本题 Redis 状态。[运行说明](../README.md#运行命令) · [复位实录](executor-05/after-reset.txt) |
| 4 · 事前预期 | 两组的预约、轮询和写入预期，以及反证与证据不足条件均在实跑前固定。[预注册判据](../design.md#内部证据与判据) |
| 5 · 真实原始证据 | 三轮均归档 Laravel worker 事件、Redis 状态、命令和退出码。每臂一次入队、待取数 1、初始尝试字段 0。[首跑](executor-05/fresh.txt) · [复位重跑](executor-05/after-reset.txt) · [独立复跑](auditor-01/replay.txt) |
| 6 · 机制证据与教学有效性 | 短组 B 均在首个 Redis 预约到期后领取相同 UUID 的尝试 2，且比放行早 4.904–4.923 秒完成。长组 A 在原预约到期前完成并清除预约，B 在原到期后仍空轮询。两个 PID、预约分值和写计数共同支持 L2 结论。[教学有效性](audit-01.md#教学有效性l2) |
| 7 · 变量控制 | 两组使用同类任务、相同的队列初态及 worker 参数。A 的释放目标只由本身的处理开始时间决定，唯一改变的处理参数为 `retry_after`。[控制条件](audit-01.md#源码控制条件与范围) |
| 8 · 局限与版本边界 | 结论覆盖所锁版本的 Redis 驱动与正常处理路径。预约以 Unix 秒计算，轮询与进程调度影响具体领取时刻。任务崩溃、幂等和其他队列后端需独立验证。[局限](../README.md#局限) |
| 9 · 静态代码与原理审查 | 独立审核核对真实 worker 入口、预约迁移与重新领取、正常完成时删除预约、进程超时和释放信号的独立路径。[审核报告](audit-01.md#源码控制条件与范围) |
| 10 · 干净环境独立复跑 | 独立审核的 PHP 容器、Redis 容器与 Redis `run_id` 均与实施不同。统筹者复查 `lab-php` 容器、网络与卷为空，无宿主端口。[审核清理](auditor-01/cleanup.txt) · [实施清理](executor-05/cleanup.txt) |
| 11 · 工程迁移与面试要点 | 排查重复写入时，用同一任务 UUID、尝试次数、预约分值与处理区间区分预约过期和进程超时。[原理分析](../README.md#原理分析) · [面试要点](../README.md#面试要点) |

sha256 95538c99e64dcfe48f82a257019dfd71493fdd321be3468b876676141a8d658f
