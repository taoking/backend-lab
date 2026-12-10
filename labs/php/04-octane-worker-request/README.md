# PHP · 04 Laravel Octane 常驻 worker 的请求对象

Octane 为每笔请求浅克隆根容器并重绑 `request`，预解析的单例却仍共享同一个服务对象，因此首轮持有 A 的单例在 B、C 两笔共读旧值 `(0 + 1 + 1) / 3 = 2/3`，逐次使用当前对象的单例实测为 `0/3`。[首轮实录](results/executor-02/fresh.txt#L671)

实验验证旧值来自哪一个 `Request` 对象。通过 `RequestReceived` 追踪容器绑定、单例身份及实际读取对象的严格引用关系，深度为 L2。[运行前设计](design.md)

## 环境配置

- 实测宿主为 macOS arm64 和 Docker Desktop，容器为 Linux arm64，使用 PHP 8.4.28 CLI、Laravel 13.46.0、Octane 2.27.0 和 RoadRunner 3.3.2。重建依赖 Docker Compose、Python 3.9+ 及构建阶段的软件包源。PHP、Composer 及 RoadRunner 镜像固定摘要，PHP 包按 `composer.lock` 安装。[Dockerfile](Dockerfile) · [Composer lock](composer.lock) · [镜像、版本及已加载扩展](results/executor-02/environment.txt)
- Compose 项目为 `lab-php`，限 1 CPU 和 512 MiB，宿主映射 `127.0.0.1:13702`。RoadRunner 的 HTTP 池固定 1 个 worker，每个 worker 最多处理 100 个请求，文件监听关闭。RPC 监听容器内 `127.0.0.1:6001`。种子文件写入容器 tmpfs。就绪探针通过同一 HTTP 端口访问 `/ready`，只读取 worker PID 和启动标记。[Compose 配置](compose.yaml) · [进程与端口实录](results/executor-02/environment.txt)

## 测试代码

- 两个绑定用同一个 `RequestReader` 类，均由 `octane.warm` 预解析。每笔 `/observe` 依次调用 `retain_first` 和 `use_current`，向两个服务传入同一个当前 `Request`。前者在首次调用时将该对象存入属性，后者每次直接使用参数。两者都从实际读取对象取合成头 `X-Lab-Marker`。[单例注册](app/LabServiceProvider.php) · [读取服务](app/RequestReader.php) · [路由](routes/web.php)
- 在默认 `RequestReceived` 监听器结束后，观测器记录根容器和沙箱的 `request` 绑定、服务是否已解析，以及两处取得的服务是否严格相等。观测器用弱引用记住首笔样本对象，给路由传递的追踪数据只有布尔值、数字 ID 和标记。[监听器配置](config/octane.php) · [观测代码](app/WorkerObservation.php)
- 客户端串行发送三笔请求，保存每笔 HTTP 状态及原始响应体。它将 worker 更换、绑定观测缺失、样本序号错位或来源对象未确认判为 `INVALID`。来源已确认而标记结果违背矩阵时，输出 `CONTRADICTED`。[HTTP 客户端](client.py)

## 运行命令

在仓库根目录执行。每轮 `run` 使用它所处 worker 的前三笔 `/observe` 请求。

```sh
cd labs/php/04-octane-worker-request
./run.sh up
./run.sh seed     # A B C
./run.sh run
./run.sh reset    # RoadRunner RPC 重启 worker，保留容器
./run.sh seed     # D E F
./run.sh run
./run.sh down
```

`reset` 等到 `/ready` 返回新的启动标记后清除当前种子。Docker 容器与历史输出可保留用于核对复位前后状态。想从首轮 A、B、C 重做时，用 `down` 后再从 `up` 开始。[五步入口](run.sh)

## 预期现象

首轮基线读出 A、A、A，逐次传入组读出 A、B、C。每笔两处容器的 `request` 都应严格等于收到的对象，且两组在各自的单例上累计调用 `1 → 2 → 3`。B、C 上基线实际读取对象应严格等于首笔 A 的对象，对照实际读取对象应严格等于本笔对象。复位后一轮按相同关系得到 D、D、D 和 D、E、F。[预注册矩阵及无效采样条件](design.md#机制观测和判据)

## 真实运行结果

2026-12-10 13:02–13:04（UTC+8）完成空实例首跑和同容器复位。首跑前 Docker 无运行容器，实验期间的 Docker 快照只有本题容器，宿主短周期负载为约 2.1。六笔样本均为 HTTP 200，两轮均达到预注册判据。[环境](results/executor-02/environment.txt) · [清理](results/executor-02/cleanup.txt)

| 轮次 | HTTP worker PID | 当前标记 | 基线读取 | 对照读取 | 两组旧读 |
| --- | ---: | --- | --- | --- | --- |
| 首跑 | 20 | A、B、C | A、A、A | A、B、C | 2/3、0/3 |
| 复位 | 102 | D、E、F | D、D、D | D、E、F | 2/3、0/3 |

- 首轮 B 的根容器与沙箱 ID 分别为 `14`、`1358`。两处 `request` 严格等于 B 的对象 `1253`。基线与对照服务分别为 `1238`、`1239`，各自在根容器与沙箱中严格相等，也与路由解析相符。基线读取对象 `1257`，`read_is_first_sample=true` 且 `read_is_current=false`，返回 A。对照读取对象 `1253`，`read_is_current=true`，返回 B。[B 的完整响应](results/executor-02/fresh.txt#L678)
- `rr workers` 在两个采样点分别列出唯一的 HTTP worker 20、102，与 HTTP 响应 PID 一致。Docker `top` 记录同一 RoadRunner 主进程和不同 PHP worker 子进程。复位时容器 ID 和启动时间保持一致，启动标记从 `a8a22e14c7d1e786` 变为 `0c150b750b5f0549`，两个服务标记均改变。D、E、F 的两组调用序号均从 1 重新计数。[首轮进程](results/executor-02/environment.txt) · [复位实录](results/executor-02/after-reset.txt)
- 第一批 `up` 在 Composer 检查扩展时失败，未产生 HTTP 样本。修复后，构建与运行共用编译了 `sockets` 和 `pcntl` 的锁定 PHP 基础层，Composer 平台检查通过。成功批次保留启动日志，`down` 后项目容器、网络及卷均为空，`127.0.0.1:13702` 返回 `ECONNREFUSED`。[首次失败](results/executor-01/failure.txt) · [成功构建](results/executor-02/fresh.txt) · [启动日志](results/executor-02/container-logs.txt) · [清理记录](results/executor-02/cleanup.txt)

## 原理分析

1. `ApplicationFactory::warm()` 在 worker 根容器中解析两个 `singleton`。`Worker::handle()` 对应用容器执行 `clone`，两个容器里的已解析条目仍引用原来的两个服务对象。这解释了各组在每轮内共享同一个实例且计数递增。[预解析实现](https://github.com/laravel/octane/blob/v2.27.0/src/ApplicationFactory.php) · [沙箱实现](https://github.com/laravel/octane/blob/v2.27.0/src/Worker.php) · [内部证据](results/executor-02/fresh.txt#L674)
2. `GiveNewRequestInstanceToApplication` 在 `RequestReceived` 时把收到的对象绑定到根容器与沙箱。容器条目的赋值不会沿着已有对象的属性修改引用。基线服务持有 A，直到 worker 退出，因而 B、C 进入时仍从 A 取标记。对照服务每次直接从传入对象取标记。严格引用观测同时解释了容器已正确重绑和读到旧值这两个现象。[重绑定实现](https://github.com/laravel/octane/blob/v2.27.0/src/Listeners/GiveNewRequestInstanceToApplication.php) · [首轮实录](results/executor-02/fresh.txt#L674)
3. RoadRunner 复位替换整个 PHP worker，新 worker 预解析两组服务。D 成为新基线的首笔对象。两轮的首笔 `spl_object_id()` 都出现 `1257`，单例数字 ID 也重复。跨 worker 用启动标记和服务标记辨别实例。每笔来源判断用 PHP `===`，数字 ID 只便于对照同时存活的对象。[复位实录](results/executor-02/after-reset.txt)

生产代码如果要在常驻服务中读取请求字段，可在业务方法调用时传入当次 `Request` 或已经提取的字段。排查陈旧请求值时，先核对 worker 与服务身份，再同时记录容器的当前请求和业务代码实际持有的请求。[Laravel Octane 请求注入说明](https://laravel.com/docs/13.x/octane#request-injection)

## 局限

- 结论覆盖锁定版本、单 RoadRunner HTTP worker、根容器预解析的两个 `singleton` 和首次业务调用捕获的请求引用。仅在沙箱内解析的绑定、worker 启动阶段直接捕获、多 worker 调度及其他 Octane 后端需要各自的生命周期证据。[设计范围](design.md#复跑口径和范围)
- 每轮三个请求通过合成头验证引用关系。延迟、内存增长、引用链规模和实际业务数据的影响均未测量。[原始样本](results/executor-02/fresh.txt#L674)

## 面试要点

- **为什么容器已经重绑，服务仍读旧值？** 根容器预解析的单例对象随浅克隆共享。`request` 条目换成了新对象，服务属性仍持有它首次捕获的对象。B 请求的两处容器绑定都指向 B，基线服务却严格等于 A。[B 的响应](results/executor-02/fresh.txt#L678)
- **如何定位旧值来自容器还是服务？** 在 `RequestReceived` 后对比根容器与沙箱绑定、单例身份，以及服务实际读取对象和事件对象的 `===` 比较。若两处绑定都正确且服务指向旧对象，先查服务是否长期持有该对象。[机制观测](results/executor-02/fresh.txt#L674)
- **worker 重启后为什么从 D 开始？** 整个 PHP worker 替换，重新预解析两组服务，新的调用序号从 1 开始。`spl_object_id()` 可能重复，用启动标记与实例标记核对进程和服务更换。[复位实录](results/executor-02/after-reset.txt)

## 独立交接

实施证据按批次记录在 [PHP 方向计划](../plan.md#实验事件)。独立复跑使用空 Compose 项目，执行 `up → seed → run → down`，核对实时输出和本页引用的复位证据。[复跑口径](design.md#复跑口径和范围) · [实施检查记录](results/executor-02/verification.txt)
