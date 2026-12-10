# PHP 面试索引

| 问题 | 证据入口 | 验证进度 |
| --- | --- | --- |
| 慢请求占满 FPM worker 时，怎样判定另一个请求在排队？ | [01 独立复跑](01-fpm-worker-queue/results/auditor-01/replay.txt) | 已验收。TCP 监听队列出现待接收连接，探针等到已有进程结束慢请求才进入 PHP。 |
| 怎样解释 FPM 状态页与 TCP 监听队列一时不同步？ | [01 独立审核](01-fpm-worker-queue/results/audit-01.md#状态滞后与-reset) | 已验收。排空后内核读数先归零，FPM master 在后续采样周期刷新状态页字段。 |
| 同路径的 PHP 文件发布后为何可能继续执行旧代码？ | [02 研究问题](README.md) | 待验证 |
| `unset()` 如何影响引用计数和循环对象的生命周期？ | [03 研究问题](README.md) | 待验证 |
