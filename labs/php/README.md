# PHP 研究路线

按 FPM 请求、OPcache 编译缓存、Zend 内存回收的顺序验证 PHP 8.4 的运行机制。进度见[任务计划](plan.md)，用于面试复习的问题见[面试索引](interview.md)。

| 题号 | 工程问题 | 最小对照与内部证据 | 入口 |
| --- | --- | --- | --- |
| 01 | 两条慢请求占用 worker 时，轻量请求在哪里等待？ | FPM 静态池为 2 或 3 个 worker。三个对照轮次均观察到 2 worker 组有一个等待连接，3 worker 组由第三个进程完成探针（L2）。 | [实验](01-fpm-worker-queue/README.md) · [验收](01-fpm-worker-queue/results/acceptance.md) |
| 02 | 发布覆盖同路径文件后，FPM 为什么可能继续执行旧代码？ | 固定 `revalidate_freq=0`，只切换 `validate_timestamps`。对齐磁盘修改时间、FPM 内脚本缓存条目和执行版本（L2）。 | [OPcache 配置](https://www.php.net/manual/en/opcache.configuration.php#ini.opcache.validate-timestamps) |
| 03 | `unset()` 后哪些对象还活着，PHP 已用内存和进程 RSS 为什么可能不同步？ | 对照成环与不成环的对象图，观察弱引用、`gc_status()` 及主动回收前后的 PHP 内存和 RSS（L2）。 | [循环回收](https://www.php.net/manual/en/features.gc.collecting-cycles.php) · [GC 状态](https://www.php.net/manual/en/function.gc-status.php) |

Octane 常驻 worker 的请求状态、Laravel Queue 的 `retry_after` 与重叠执行保留为后续候选。相关机制见 [Octane 请求注入](https://laravel.com/docs/13.x/octane#request-injection) · [Laravel 队列超时](https://laravel.com/docs/13.x/queues#job-expirations-and-timeouts)。

## 共享环境

Compose 项目为 `lab-php`，宿主机方向端口段为 `13700–13799`。01 仅向本机暴露 `127.0.0.1:13700`，FPM 业务监听与状态监听位于容器网络内。按单题使用、清理实验资源，PHP 和 Nginx 镜像以单题设计为准。
