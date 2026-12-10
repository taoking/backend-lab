# 01 PHP-FPM worker 饱和与排队 · 运行前设计

用户确认纯 PHP 路线与 01 → 02 → 03 的顺序。首题验证两条慢请求占用 worker 时，第三条轻量请求是在 FastCGI 监听队列等待，还是已经开始执行 PHP。深度 L2，主结论由池状态、监听队列与请求时间线给出。

## 固定环境

- PHP `8.4.28`，`php:8.4.28-fpm-bookworm@sha256:e4b1eec29a5be22428aa93fb43da75a0e39006e403da0c3e93631dde92f067df`，Linux arm64。PHP 服务限制 1 CPU、256 MiB。
- Nginx `1.30.8`，`nginx:1.30.8-alpine@sha256:8eb04fe3b385090e9aa02961f77398ad09b6bf33ab07f6669a5bb7acce22c0d3`。Nginx 服务限制 0.5 CPU、64 MiB。若共享同一个 PHP 服务承载两个候选池，每次仅向其中一池发业务请求，并核对两池的实际进程配置。
- Compose 项目 `lab-php`，唯一宿主监听 `127.0.0.1:13700`。业务 FastCGI 用容器内 TCP，监听 backlog 固定 64。各池通过独立 `pm.status_listen` 提取状态。Nginx 上游与客户端超时至少 20 秒，覆盖整个采样及排空窗口。
- 每组输入为两条带唯一 ID 的慢请求、一条轻量探针。固定同一业务代码、请求次序、驻留方式、释放规则和观测频率；只改变静态池 worker 数。每次从相同的空闲池与干净的标记文件状态开始。

## 对照与时序

| 分组 | FPM 参数 | 慢请求占用期间的预期 |
| --- | --- | --- |
| 基线 | `pm = static`，`pm.max_children = 2` | 两个 worker 忙，至少一个连接等待。轻量探针在至少一个慢请求释放之后进入 PHP。 |
| 对照 | `pm = static`，`pm.max_children = 3` | 两个 worker 忙，第三个可用。轻量探针在慢请求释放前进入 PHP 并完成。 |

先等待两条慢请求进入 FPM、各自通过同一闩锁等待放行，并记录不同 worker PID。确认此时两组都是两个业务 worker 处于活跃状态，再发探针。两组均从发探针起保留 3 秒观测窗口，期满放行两条慢请求，随后验证三个请求完整结束。测试端和 PHP 端分别保留单调顺序或时间记录，通过请求 ID 与放行门状态对齐。配置固定的失败期限，排除客户端串行化或提前超时。

## 机制证据与判据

- 保留就绪后、两条慢请求已进入、探针发送后的占用期、放行排空后的 FPM 状态原文，至少包括 `active processes`、`idle processes`、`total processes`、`listen queue` 和 `max listen queue`。记录探针已到达 FastCGI 业务监听的证据，至少以正的队列读数或 Linux TCP 监听 `Recv-Q` 复核。若 FPM 队列采样没有捕捉到积压，保留原始样本并记录 Linux 监听队列与端口的映射。`max children reached` 可一并留存，饱和判定取活跃数与队列证据。
- 由相同容量和输入前置条件、两组内部状态与入口时序共同给出结论。若有效的 `2` worker 组在两条慢请求仍各占一进程时接纳探针，或有效的 `3` worker 组仍有第三个空闲 worker 且探针持续在该池监听队列等待，推翻对应预期。若池参数、屏障、代理转发或队列可见性未被证明，将该轮标为证据不足，保留日志并补采。
- 实施者留存空环境首跑及同实例复位重跑。独立审核员从新实例运行一次 `up → seed → run → down`，静态核查 `reset` 并核对实施者复位实录。各轮须能复核两个活跃 worker、对应组的监听队列与探针相对放行的顺序。耗时允许波动，仅用来辅助排障。记录背景负载与实际版本，结束后核验 Compose 资源及端口已释放。

结论限于本实验的静态池、请求形态和版本。动态扩容、生产负载容量及 502/504 映射需要另做对照。[FPM 配置](https://www.php.net/manual/en/install.fpm.configuration.php) · [FPM 状态页](https://www.php.net/manual/en/fpm.status.php)
