# PHP 面试索引

| 问题 | 证据入口 | 验证进度 |
| --- | --- | --- |
| 慢请求占满 FPM worker 时，怎样判定另一个请求在排队？ | [01 独立复跑](01-fpm-worker-queue/results/auditor-01/replay.txt) | 已验收。TCP 监听队列出现待接收连接，探针等到已有进程结束慢请求才进入 PHP。 |
| 怎样解释 FPM 状态页与 TCP 监听队列一时不同步？ | [01 独立审核](01-fpm-worker-queue/results/audit-01.md#状态滞后与-reset) | 已验收。排空后内核读数先归零，FPM master 在后续采样周期刷新状态页字段。 |
| 同路径的 PHP 文件发布后为何可能继续执行旧代码？ | [02 独立复跑](02-opcache-release/results/auditor-01/replay.txt) | 已验收。关闭校验后仍命中该路径的旧字节码，开启同次校验时 mtime 变化导致重新编译。 |
| OPcache 显式失效后状态列表仍有旧条目，怎样核对发布生效？ | [02 独立审核](02-opcache-release/results/audit-01.md#干净环境与独立实测) | 已验收。同一 FPM 的缓存可用性转为 `false`，下一次执行 v2 并重建条目。 |
| `unset()` 如何影响引用计数和循环对象的生命周期？ | [03 独立复跑](03-zend-cycle-gc/results/auditor-01/replay.txt) | 已验收。无环组在撤销外部强引用后归零，成环组保持 256 个存活对象，直到执行循环收集。 |
| 怎样解读 `roots`、`collected` 和进程 RSS？ | [03 独立审核](03-zend-cycle-gc/results/audit-01.md) | 已验收。独立探针区分候选根与目标存活，主对照比较 PHP 已用、Zend 保留和 RSS 的变化。 |
| Octane 更新了当前 `Request`，为什么常驻单例还能读到首笔值？ | [04 独立复算](04-octane-worker-request/results/auditor-01/recompute.txt) | 已验收。根容器和沙箱绑定均指向当次请求，预解析的单例仍保留首笔请求的引用，连续三笔中旧读 2/3。 |
| 怎样证明单例的请求引用随 worker 复位？ | [04 复位实录](04-octane-worker-request/results/executor-02/after-reset.txt) | 已验收。容器不变且 worker 与服务标记更新，两组调用计数回到 1，持有组从 A 改为新一轮的 D。 |
| Laravel Redis 队列为什么可能把同一任务交给两个仍在运行的 worker？ | [05 独立复算](05-queue-retry-after/results/auditor-01/recompute.txt) | 已验收。预约到期后的轮询可迁回同一任务，首个 worker 仍在处理，两个 PID 分别执行尝试 1 和 2。 |
| 怎样区分 `retry_after` 与 worker 的 `--timeout`，排查重复业务写入？ | [05 独立审核](05-queue-retry-after/results/audit-01.md#源码控制条件与范围) | 已验收。对齐同一 UUID 的尝试、预约分值和两个进程的处理区间。固定进程超时 15 秒，短预约可在首个进程尚活跃时再次领取，长预约组在到期前完成并清除预约。 |
| 任务被执行两次时，数据库怎样只入账一次？ | [06 独立审核](06-queue-idempotency/results/audit-02.md) | 已验收。用业务主键记录成功处理，将它与流水写入同一事务。两组同 UUID 都领取两次，直接组入账两笔，去重组一次提交、一次主键冲突后回滚。 |
