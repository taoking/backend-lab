# PHP · 01 FPM worker 饱和与监听队列

FPM 静态池由空闲 worker 接手 FastCGI 请求，两条慢请求各占一个 worker 时，`2 − 2 = 0` 的池在五次占用期采样中均有一条连接排队，`3 − 2 = 1` 的池则让探针在放行前完成。[首跑原始输出](results/executor-03/fresh.txt)

[运行前设计](design.md)把问题落实到 PHP 的入口时序。实验用 FPM 池状态、Linux TCP 监听队列和 PHP 请求轨迹三种内部信号验证，深度为 L2。

## 环境配置

[Compose 配置](compose.yaml)锁定 Linux arm64 的 PHP-FPM `8.4.28` 和 Nginx `1.30.8` 镜像摘要。FPM 限制为 1 CPU、256 MiB，Nginx 为 0.5 CPU、64 MiB。宿主机需要 Docker Compose 和 `curl`，唯一发布端口为 `127.0.0.1:13700`。PHP 压测客户端在 FPM 容器内通过 HTTP 访问 Nginx，也能直接读取该容器的 `/proc/net/tcp`。

[两个 FPM 静态池](php-fpm.conf)共用同一个 FPM 容器和业务脚本，分别使用 2、3 个业务 worker，业务 backlog 均为 64。业务监听端口是 `9000`、`9010`，各自通过 `pm.status_listen` 在 `9001`、`9011` 提供独立状态入口。[Nginx 路由](nginx.conf)按池映射业务和状态，FastCGI 超时和压测客户端超时均为 25 秒。

## 测试代码与时序

[客户端 `experiment.php`](experiment.php)用 `curl_multi` 发起并发请求。[业务端 `work.php`](work.php)把请求 ID、worker PID、`hrtime(true)` 和闩锁状态写入轨迹。两个池轮流执行同一套步骤。

1. 客户端持有同一个文件闩锁的排他锁，发送 `slow-1` 和 `slow-2`。两条请求进入 PHP 后尝试取得共享锁，持续占用各自的 worker。客户端确认 PID 不同，且状态页显示两个业务 worker 活跃。
2. 发出 `probe`，保持闩锁关闭 3 秒，约每 500 毫秒读取 FPM 状态原文和业务 TCP 监听行。探针进入 PHP 时记录闩锁状态，随后直接返回。
3. 客户端写入放行标记并解锁，核对三个 HTTP 响应的 ID 和 PID，再确认 FPM 与 Linux 队列都归零。`/proc/net/tcp` 的 `0A` 是监听 socket，`tx_queue:rx_queue` 的右半列为十六进制 `Recv-Q`。业务端口 `9000`、`9010` 在原始行中分别写作 `2328`、`2332`。

## 运行命令

```sh
cd labs/php/01-fpm-worker-queue
./run.sh up      # 经宿主回环和容器内 HTTP 验证业务路径、状态页和空闲池
./run.sh seed    # 准备两组闩锁与固定请求 ID
./run.sh run     # 按 2、3 worker 的顺序采样并验证结果
./run.sh reset   # 验证业务排空，清掉 tmpfs 上的闩锁与轨迹
./run.sh seed
./run.sh run
./run.sh down    # 移除 lab-php 容器、网络和临时挂载
```

`reset` 保留两个容器和 FPM master，池启动时间、PID 和累计计数延续。每轮从空闲 worker、当前队列为零和干净的闩锁开始。若某条命令失败，可先保留该轮输出，再执行 `./run.sh down` 清理。

## 预期现象

- 2 worker 组的两个进程都活跃，探针派发一个业务 FastCGI 连接，监听队列能观察到积压。探针进入 PHP 时闩锁已打开，并复用已经退出慢请求的 worker。
- 3 worker 组在发送探针前有两个活跃、一个空闲 worker。探针应由第三个 worker 执行，并在闩锁打开前返回成功。
- 两条慢请求仍占用两个进程时，若 2 worker 组已经执行探针，或 3 worker 组第三个进程仍空闲且探针持续在监听队列等待，预期被推翻。池配置、屏障或代理路径无法确认，或 2 worker 组始终缺少正的监听队列读数时，该轮证据不足。

## 真实运行结果

2026-12-10 在 Docker Desktop Linux arm64、Engine `29.4.2`、Compose `v5.1.3` 执行。执行前后两次宿主 `uptime` 的 1 分钟负载分别为 `1.92`、`1.93`，两次 Docker 容器清单均为空。环境日志留有镜像摘要、CPU 和内存限制、实际 FPM 配置以及两个业务池和状态进程的 PID。[环境输出](results/executor-03/environment.txt)

表中 `active / idle / total`、FPM `listen queue / max listen queue` 与 Linux `Recv-Q` 均取放行前五次采样。`进入 PHP − 解锁起点` 由原始的两个单调时钟读数相减，负值表示先进入 PHP。

| 轮次 | 业务 worker | active / idle / total | FPM 当前 / 最大队列 | Linux `Recv-Q` | 慢请求 PID → 探针 PID | 进入 PHP − 解锁起点 |
| --- | ---: | --- | --- | ---: | --- | ---: |
| [首跑](results/executor-03/fresh.txt) | 2 | 2 / 0 / 2 | 1 / 1 | 1 | 7, 8 → 8 | +1.076 ms |
| [首跑](results/executor-03/fresh.txt) | 3 | 2 / 1 / 3 | 0 / 0 | 0 | 10, 11 → 9 | −3,001.864 ms |
| [复位重跑](results/executor-03/after-reset.txt) | 2 | 2 / 0 / 2 | 1 / 1 | 1 | 7, 8 → 7 | +0.943 ms |
| [复位重跑](results/executor-03/after-reset.txt) | 3 | 2 / 1 / 3 | 0 / 0 | 0 | 9, 11 → 10 | −3,008.974 ms |

两轮各六条业务请求均返回 HTTP 200。两次基线都在探针进入前观测到慢请求从相同 PID 退出，两次对照都在放行前收到探针 HTTP 响应。两个容器的 ID、启动时间和业务 worker PID 集合在 `reset` 前后相同。[首跑](results/executor-03/fresh.txt) · [同实例复位](results/executor-03/after-reset.txt) · [资源清理](results/executor-03/cleanup.txt)

批次 01 在运行输入前中断，原因是环境采集调用了镜像中缺失的 `ps`，随后改用 `/proc/1/task/1/children` 和 `cmdline`。批次 02 已记录基线占用期的两类队列读数和请求顺序，立即排空检查时 FPM `listen queue` 仍为 `1`、Linux `Recv-Q` 已为 `0`，流程停止于基线。批次 03 保留排空即时样本，每隔 250 毫秒复采一次，最多等待 3 秒，两轮基线的 FPM 读数下一次采样即归零。归档仅清理了行尾空白。[批次 01 环境](results/executor-01/environment.txt) · [批次 02 基线](results/executor-02/fresh.txt) · [批次 03 首跑](results/executor-03/fresh.txt)

## 原理分析

Nginx 向业务监听端口建立 FastCGI 连接。基线的慢请求在 PHP 中持有两个 worker，FPM `active processes = 2`、`idle processes = 0`。此时 TCP 连接已进入业务监听的接收队列，FPM `accepted conn` 在五次占用期采样中保持 `4`，放行后升至 `5`。同一批 Nginx 记录的基线探针上游连接时间为 `0.000` 秒，首包等待约 `3.013` 秒，PHP 入口事件又晚于同 PID 的慢请求退出。这些信号把等待定位到 FPM 业务监听排队。[首跑状态、PHP 轨迹与 Nginx 日志](results/executor-03/fresh.txt)

3 worker 组新增的一个业务进程可以在两条慢请求仍等待时执行探针。独立状态进程在两组中都能及时返回，主要用于观测业务池。排查类似现象时，可把当前 active、idle 与队列读数按时间对齐，再用请求入口日志判断连接何时真正进入 PHP。实测饱和期间 `max children reached` 始终为 `0`，排空后的 `max listen queue` 仍保留 `1`，两个计数都需要与当时的业务状态一起解读。[复位重跑状态原文](results/executor-03/after-reset.txt)

## 局限

结论适用于 PHP-FPM `8.4.28` 静态池、Nginx `1.30.8`、TCP FastCGI 监听和两条闩锁阻塞请求。本实验验证队列位置与请求顺序。各组 PID 和耗时随调度而变化，半秒采样也可能略过更短的队列瞬态。动态扩容、生产 worker 容量、内存规划、吞吐和延迟分位数、监听溢出及 502/504 映射均需各自的实验条件。

## 面试要点

- **两条慢请求占满静态池，第三条请求在哪里等？** 本实验中 Nginx 已连到 FPM，并观察到业务监听队列有一个待接手连接。放行后，结束慢请求的同一个 worker 执行了探针。[2 worker 组](results/executor-03/fresh.txt#L178)
- **状态页如何在业务 worker 全忙时返回？** `pm.status_listen` 由独立状态进程监听，状态查询在业务端口有排队连接时仍返回对应池的状态。[进程列表](results/executor-03/environment.txt#L159) · [占用期采样](results/executor-03/fresh.txt#L93)
- **看到 `max children reached = 0` 能排除静态池饱和吗？** 这次两个 worker 全忙、监听队列为 `1` 时该计数仍为 `0`。优先核对当前 active、idle、业务队列和请求阶段。[基线状态](results/executor-03/fresh.txt#L93)

## 独立交接

[PHP 方向计划](../plan.md)记录本轮实施事件。独立审核按 [design.md](design.md) 在新实例执行 `up → seed → run → down`，并核对实施者的 `reset` 复跑记录。
