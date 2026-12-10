# PHP 研究路线

从 FPM 请求、OPcache 编译缓存和 Zend 内存回收，延伸到 Laravel Octane 的请求生命周期及 Redis 队列的任务预约。进度见[任务计划](plan.md)，用于面试复习的问题见[面试索引](interview.md)。

| 题号 | 工程问题 | 最小对照与内部证据 | 入口 |
| --- | --- | --- | --- |
| 01 | 两条慢请求占用 worker 时，轻量请求在哪里等待？ | FPM 静态池为 2 或 3 个 worker。三个对照轮次均观察到 2 worker 组有一个等待连接，3 worker 组由第三个进程完成探针（L2）。 | [实验](01-fpm-worker-queue/README.md) · [验收](01-fpm-worker-queue/results/acceptance.md) |
| 02 | 发布覆盖同路径文件后，FPM 为什么可能继续执行旧代码？ | 关闭校验组继续命中 v1，开启组根据不同的 mtime 首次访问即执行 v2。显式失效后两组都执行 v2（L2）。 | [实验](02-opcache-release/README.md) · [验收](02-opcache-release/results/acceptance.md) |
| 03 | `unset()` 后哪些对象还活着，PHP 已用内存和进程 RSS 为什么可能不同步？ | 无环组 256 个对象在移除外部强引用后释放，成环组 256 个对象在显式 GC 后释放。弱引用、GC 状态和三种内存读数均有实测（L2）。 | [实验](03-zend-cycle-gc/README.md) · [验收](03-zend-cycle-gc/results/acceptance.md) |
| 04 | Octane 的同一 worker 处理连续请求时，单例持有的 `Request` 来自哪一次？ | 首跑、复位和独立复跑均观察到持有首次 `Request` 的单例旧读 2/3，逐次传入当次 `Request` 的单例旧读 0/3。容器绑定和引用身份追踪解释了差异（L2）。 | [实验](04-octane-worker-request/README.md) · [验收](04-octane-worker-request/results/acceptance.md) |
| 05 | Redis 队列的预约先到期时，同一 Laravel 任务为何会重叠执行？ | 固定 worker 超时 15 秒，`retry_after` 为 3 秒时同 UUID 的两个尝试重叠并写入两次，为 20 秒时首个 worker 到期前清除预约并写入一次。三轮结果一致（L2）。 | [实验](05-queue-retry-after/README.md) · [验收](05-queue-retry-after/results/acceptance.md) |
| 06 | 两个 Laravel worker 执行同一任务时，怎样避免重复入账？ | 固定短预约触发重叠执行，两组均执行两次。MySQL 唯一键同事务去重使已提交流水从 2 笔降为 1 笔，重复尝试收到 1062 后回滚（L2）。 | [实验](06-queue-idempotency/README.md) · [验收](06-queue-idempotency/results/acceptance.md) |

## 共享环境

Compose 项目为 `lab-php`，宿主机方向端口段为 `13700–13799`。01 和 02 的 Nginx 分别绑定至 `127.0.0.1:13700` 和 `127.0.0.1:13701`，FPM 监听位于容器网络内。03 使用隔离的 CLI 容器，04 使用回环端口 `13702`，05 的 PHP 和 Redis 在内部网络通信。03、05 和 06 无宿主端口。按单题使用和清理资源，镜像以单题设计为准。
