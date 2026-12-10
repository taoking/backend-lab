# PHP 01 · FPM worker 饱和与排队验收书

2026-12-10，统筹者 `php-01-coordinator` 基于预注册设计 `7623b7e`、实施 `a6a7f97` 与独立审核 `7af768e` 签收。实施首跑、同实例复位重跑及独立新实例复跑均各完成两组。[独立审核](audit-01.md) · [逐组复算](auditor-01/verification.txt)

decision PASS

| 门禁 | 核验结果 |
| --- | --- |
| 1 选题确认与假设 | 用户确认纯 PHP 首题，预注册解释池占用对下一条请求进入 PHP 的影响。[设计](../design.md) |
| 2 环境与版本 | PHP-FPM 8.4.28、Nginx 1.30.8 的镜像摘要、arm64 与资源限制和设计一致。[独立环境](auditor-01/environment.txt) |
| 3 清晰实现与命令 | 五步入口、闩锁与请求轨迹有明确说明，复位重跑保留同一实例。[运行命令](../README.md#运行命令) · [复位实录](executor-03/after-reset.txt) |
| 4 事前预期 | 设计预先定义两组的占用、队列和放行前后的探针行为，以及反例和无效条件。[预注册判据](../design.md#机制证据与判据) |
| 5 真实原始证据 | 三轮合计 18 条业务请求均返回 HTTP 200。各轮保留状态页、监听行、PHP 请求轨迹和代理日志。[首跑](executor-03/fresh.txt) · [复位](executor-03/after-reset.txt) · [独立复跑](auditor-01/replay.txt) |
| 6 机制证据与教学有效性 | 每组各 15 次占用期采样中，2 worker 组 FPM 等待数与内核 `Recv-Q` 均为 1，3 worker 组均为 0。探针在 2 worker 组于放行后复用一个慢请求进程，3 worker 组在放行前由第三个进程完成。[逐组复算](auditor-01/verification.txt) |
| 7 变量控制 | 每组相同的两条慢请求先分别占住一个进程，随后发送探针并等待约 3 秒。业务脚本、TCP backlog、超时和采样方式相同，静态池业务进程数为 2 或 3。[独立复跑](auditor-01/replay.txt) |
| 8 局限与版本边界 | 结论限固定版本、静态池、TCP FastCGI 与合成慢请求。状态页队列可能滞后于内核，历史峰值在排空后保留。[局限](../README.md#局限) · [审核](audit-01.md#状态滞后与-reset) |
| 9 静态代码与原理审查 | 独立审核检查路由、PID、单调时钟、闩锁时序、队列读数、复位及失败批次处置。[审核报告](audit-01.md) |
| 10 干净环境独立复跑 | 审核容器 ID 与实施不同，统筹者复核 `lab-php` 容器、网络、卷及 `13700` 无残留。[环境](auditor-01/environment.txt) · [清理](auditor-01/cleanup.txt) |
| 11 工程迁移与面试 | 将 FPM 当前活跃数、TCP 监听队列与业务入口对齐，可区分排队和 PHP 内执行慢。[面试要点](../README.md#面试要点) |

sha256 50bb02f2025b84015ce72582b99511a6c68ee4c060646f6931eae55b9546d814
