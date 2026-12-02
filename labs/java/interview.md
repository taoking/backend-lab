# Java 面试索引

| 问题 | 证据入口 | 验证进度 |
| --- | --- | --- |
| 任务已经排队，线程池为什么还没达到最大线程数？ | [01 逐次提交输出](01-thread-pool-saturation/results/auditor-01/fresh.txt) | 已验收。达到核心线程数后优先入队，队列满后才尝试扩容 |
| 队列容量怎样影响突发请求的排队和拒绝？ | [01 实验与面试要点](01-thread-pool-saturation/README.md#面试要点) | 已验收。小队列在本次突发中更早触发扩容，线程和队列同时饱和后拒绝 |
| FIFO 队列能保证整个线程池按提交顺序启动任务吗？ | [01 放行前任务集合](01-thread-pool-saturation/results/auditor-01/after-reset.txt) | 已验收。后提交的第 5、6 个任务由新增线程接手，较早提交的第 3、4 个任务仍在队列 |
| 固定下游容量时，虚拟线程会怎样改变吞吐、P99 和线程占用？ | [02 实验与面试要点](02-virtual-threads-io/README.md#面试要点) | 已验收。128 并发下，客户端 OS 线程峰值样本从 154 降到 33，两组吞吐与 P99 区间重叠 |
| JDK 21 怎样判断是否发生虚拟线程 pinning？ | [02 独立持锁事件](02-virtual-threads-io/results/auditor-01/fresh-jfr-monitor.txt) | 已验收。私有 monitor 内睡眠时，JFR 事件堆栈定位到持锁阻塞点 |
| 怎样用停顿、吞吐和 CPU 开销评估 GC？ | [研究路线](README.md) | 候选 |
| 怎样区分短期分配高峰和持续对象保留？ | [04 四轮诊断复算](04-heap-retention/results/auditor-01/verification.txt) | 已验收。相同写入量下，有界组 GC 后计数保持 128，无界组增长至 2,048 |
| 类直方图发现存活对象增长后，怎样定位保留它们的字段？ | [04 独立审核](04-heap-retention/results/audit-01.md) | 已验收。沿堆转储中的对象 ID 和引用边追到静态 `CACHE`，清空后复测目标类计数 |
