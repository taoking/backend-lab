# 04 Laravel Octane 常驻 worker · 运行前设计

按用户指定的 PHP 04，在同一个真实 Octane HTTP worker 中发送连续请求，验证常驻单例留住首次 `Request` 后，后续调用读取的是哪一次请求。实验深度为 L2，通过 worker 与服务身份、容器绑定、实际读对象和严格引用相等性定位旧值来源。输入仅为合成标记。

## 固定环境和对照

- PHP 8.4.28，Laravel 13.46.0，Laravel Octane 2.27.0，RoadRunner 3.3.2。PHP 使用 `php:8.4.28-fpm-bookworm@sha256:e4b1eec29a5be22428aa93fb43da75a0e39006e403da0c3e93631dde92f067df` 内的 CLI，RoadRunner 二进制从 `ghcr.io/roadrunner-server/roadrunner:3.3.2@sha256:2d7d5af0bc7ec1c25db47f18e2ff1c3272d04ed9edfd37514a8815c178389114` 提取。提交 Composer lock，连同实测的 PHP 扩展、版本和镜像标识记录复跑环境。
- Compose 项目 `lab-php`，1 CPU、512 MiB。HTTP 映射 `127.0.0.1:13702`，在容器内运行 RoadRunner，单 HTTP worker，`max-requests=100`，关闭文件监听，RPC 仅容器内回环。无数据库和持久数据。就绪探针不调用受测服务。
- 在 `octane.warm` 中预解析同一读取服务类的两个 `singleton` 绑定，使它们都进入 worker 根容器。每笔实验 HTTP 请求按固定顺序调用两组，传入同一个当前 `Request`。基线在首次调用时把该对象存入属性，以后从该属性读取。对照在调用时直接读取当次传入的参数。唯一变化是服务是否保留首次请求对象的强引用。

## 机制观测和判据

Octane 启动时预解析单例，每次收到 HTTP 请求时浅克隆应用容器。`RequestReceived` 的默认监听器更新根容器和请求沙箱的 `request` 绑定。浅克隆共享已解析的服务对象，重绑定只改变容器内的引用，服务对象属性中原有的引用可继续指向首次请求。

在 `RequestReceived` 默认监听器之后记录根容器与沙箱是否为两个对象、两处 `request` 绑定是否严格等于收到的 `Request`、当前标记，以及两组在根容器与沙箱中的实例身份。路由从当前容器解析两个服务并记录 worker PID、进程内启动/实例标记、两组调用序号、当前/实际读取的 `Request` 对象 ID、读取对象与当前对象是否严格相等、实际标记。用标记和严格引用相等判断身份。`spl_object_id()` 可在对象释放后复用，仅用于同时存活对象和仍被保留的首次对象。

| 连续请求 | 当前标记 | 持有首次 `Request` | 每次传入 `Request` |
| --- | --- | --- | --- |
| 第 1 个 | A | A，与当前对象相同 | A，与当前对象相同 |
| 第 2 个 | B | A，仍是首次对象 | B，与当前对象相同 |
| 第 3 个 | C | A，仍是首次对象 | C，与当前对象相同 |

在一个 worker、两组实例各自稳定、序号从 1 到 3、容器绑定均已更新的前提下，基线 2/3 旧读、对照 0/3 且引用如表，支持假设。如果基线已确实留住首次 `Request` 却跟随 B、C，或对照确实使用当前 `Request` 却读到 A，记录为与假设不符并检查对象与标记的变化。如遇 worker 更换、首笔样本前已调用受测服务、绑定更新或追踪缺失、标记不唯一、非成功 HTTP 响应，保留原始输出并补采整组。若两组均读到当前值，先核实根容器预解析和两组实例实际得到复用，区分假设被推翻和干预未生效。

## 复跑口径和范围

实施者从空 Compose 项目运行一轮 A → B → C，再通过 `reset` 重新启动本题 worker，运行 D → E → F，验证新实例持有 D。核对复位前后实例标记变化及计数从 1 起步，PID 可复用。审核员从干净项目执行一次 `up → seed → run → down`，用自己的请求及原始输出核对相同的矩阵和环境，审阅复位证据与代码。保留背景负载、启动与清理记录。本题判据是确定性状态关系，无性能采样。

结论只覆盖已在 worker 根容器预解析的服务及首次运行时捕获。仅在请求沙箱内解析的绑定、在 worker 启动阶段直接捕获请求、多 worker 调度和其他 Octane 后端各有独立生命周期条件。[Octane 请求注入](https://laravel.com/docs/13.x/octane#request-injection) · [应用预解析](https://github.com/laravel/octane/blob/v2.27.0/src/ApplicationFactory.php) · [请求沙箱](https://github.com/laravel/octane/blob/v2.27.0/src/Worker.php) · [重绑定监听器](https://github.com/laravel/octane/blob/v2.27.0/src/Listeners/GiveNewRequestInstanceToApplication.php)
