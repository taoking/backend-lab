# Java 面试索引

| 问题 | 证据入口 | 验证进度 |
| --- | --- | --- |
| 任务已经排队，线程池为什么还没达到最大线程数？ | [01 逐次提交输出](01-thread-pool-saturation/results/auditor-01/fresh.txt) | 已验收。达到核心线程数后优先入队，队列满后才尝试扩容 |
| 队列容量怎样影响突发请求的排队和拒绝？ | [01 实验与面试要点](01-thread-pool-saturation/README.md#面试要点) | 已验收。小队列在本次突发中更早触发扩容，线程和队列同时饱和后拒绝 |
| FIFO 队列能保证整个线程池按提交顺序启动任务吗？ | [01 放行前任务集合](01-thread-pool-saturation/results/auditor-01/after-reset.txt) | 已验收。后提交的第 5、6 个任务由新增线程接手，较早提交的第 3、4 个任务仍在队列 |
| 固定下游容量时，虚拟线程会怎样改变吞吐、P99 和线程占用？ | [02 实验与面试要点](02-virtual-threads-io/README.md#面试要点) | 已验收。128 并发下，客户端 OS 线程峰值样本从 154 降到 33，两组吞吐与 P99 区间重叠 |
| JDK 21 怎样判断是否发生虚拟线程 pinning？ | [02 独立持锁事件](02-virtual-threads-io/results/auditor-01/fresh-jfr-monitor.txt) | 已验收。私有 monitor 内睡眠时，JFR 事件堆栈定位到持锁阻塞点 |
| 怎样用停顿、吞吐和 CPU 开销评估 GC？ | [03 六套对照](03-gc-collectors/results/acceptance.md#实施与独立复跑汇总) | 已验收。同一负载同时比较吞吐、单位工作 CPU、全局停顿 P99 和最大值、工作批次 P99。Parallel 本次最高吞吐伴随每轮一次 Full GC。 |
| 为什么全局停顿更短，工作批次仍可能更慢？ | [03 分代 ZGC 日志读法](03-gc-collectors/README.md#分代-zgc-把标记和搬迁的主要工作放在并发阶段) | 已验收。分代 ZGC 本次全局停顿 P99 为 3–6 μs，单次分配等待最长 8.783 ms，批次 P99 高于 G1。 |
| 为什么看了 GC P99 还要核对最大值和事件类型？ | [03 Parallel 日志计算示例](03-gc-collectors/README.md#从原始数值算出吞吐p99-和-cpu) | 已验收。首套的 103 次暂停中，P99 为 0.652 ms，同时有 6.239 ms 的 Full GC。 |
| 怎样区分短期分配高峰和持续对象保留？ | [04 四轮诊断复算](04-heap-retention/results/auditor-01/verification.txt) | 已验收。相同写入量下，有界组 GC 后计数保持 128，无界组增长至 2,048 |
| 类直方图发现存活对象增长后，怎样定位保留它们的字段？ | [04 独立审核](04-heap-retention/results/audit-01.md) | 已验收。沿堆转储中的对象 ID 和引用边追到静态 `CACHE`，清空后复测目标类计数 |
| 为什么 `volatile ready` 可以发布先写入的普通字段？ | [05 独立审核与原始计数](05-safe-publication/results/audit-01.md) | 已验收。标记写读串起 happens-before 关系；普通组零旧值只描述本次采样。 |
| 为什么 `volatile count++` 仍会丢失更新？ | [06 原始字节码与对照数据](06-atomic-counter/README.md#原理分析) | 已验收。其他线程可以插入字段读写之间，`AtomicInteger.incrementAndGet()` 将读改写作为一个原子操作。 |
| 为什么 `ThreadLocal` 可能让复用的工作线程把上个请求的值带给下个请求？ | [07 异常路径复跑](07-threadlocal-cleanup/results/auditor-01/fresh.txt) | 已验收。A 的 Future 异常结束后，同一线程仍运行 B；是否执行 `remove()` 决定 B 首次读取的结果。 |
| 调用 `CompletableFuture.orTimeout()` 后，线程池为什么还可能满载？ | [08 队列与底层任务现场](08-future-timeout/results/auditor-01/fresh.txt) | 已验收。超时让 Future 异常完成；本次底层任务仍占用线程，直到闩锁放行。 |
| 两个线程都处于 `BLOCKED`，怎样判断是否死锁？ | [09 独立审核与现场](09-lock-order/results/audit-01.md) | 已验收。按等待锁和持有者恢复等待边，形成循环才构成本实验的监视器死锁。 |
| 如何区分虚拟线程的并发容量和线程峰值？ | [10 独立审核与逐波计数](10-virtual-thread-capacity/results/audit-01.md) | 同看在途量、波前基线和绝对 OS 线程峰值。通过报错时点、FD 和服务端读数识别先触及的限制。 |
| 如何区分写线程没有执行和 C2 自旋不再读取字段？ | [11 机器码与独立复跑](11-safe-publication-c2/results/audit-01.md) | 对齐写者完成、读取字段的指令、回边目标和子进程退出状态。 |
