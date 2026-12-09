# Java 研究路线

[任务计划](plan.md) · [面试索引](interview.md) · [专题知识地图](../../governance/research.md)

| 研究问题 | 先修节点 | 机制与工程场景 | 一手资料 | 证据与优先级 |
| --- | --- | --- | --- | --- |
| [01 线程池饱和时怎样排队、扩容和拒绝](01-thread-pool-saturation/README.md) | Java 线程、阻塞队列、闩锁 | 单次任务突发期间，追踪核心线程、队列容量和最大线程数如何共同决定拒绝 | [ThreadPoolExecutor](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/ThreadPoolExecutor.html) | 已验收。容量 6 时池大小保持 2，容量 2 时池扩到 4 并拒绝第 7、8 个任务。[验收](01-thread-pool-saturation/results/acceptance.md) |
| [02 阻塞 I/O 下，平台线程与虚拟线程有何差异](02-virtual-threads-io/README.md) | 线程执行模型、并发与吞吐 | 固定下游容量，比较吞吐、P99 和线程占用。单独对照 JDK 21 pinning 并取证 | [Java 21 虚拟线程](https://docs.oracle.com/en/java/javase/21/core/virtual-threads.html) | 已验收。128 并发时平台和虚拟线程组的 OS 线程峰值样本为 154 和 33，吞吐与 P99 区间重叠。[验收](02-virtual-threads-io/results/acceptance.md) |
| [03 Parallel、G1 与分代 ZGC 怎样取舍](03-gc-collectors/README.md) | 堆、对象可达性、分代、GC 停顿 | 固定堆和分配负载，对比吞吐、CPU、全局暂停和分配等待 | [Java 21 GC 指南](https://docs.oracle.com/en/java/javase/21/gctuning/available-collectors.html) | 已验收。六套中 Parallel 吞吐最高，分代 ZGC 全局暂停 P99 为 3–6 μs，同时有毫秒级分配等待。[合并数据](03-gc-collectors/results/acceptance.md#实施与独立复跑汇总) |
| [04 JVM 堆内存泄漏怎样排查](04-heap-retention/README.md) | 堆对象、可达性、GC Roots | 比较有界缓存与持续保留对象，以 GC 后存活量、类直方图和堆转储追踪保留关系 | [Java 21 jcmd](https://docs.oracle.com/en/java/javase/21/docs/specs/man/jcmd.html) | 已验收。有界组每批保留 128 个实例，无界组增至 2,048 个。八份转储均确认静态缓存引用链，清空后两组均归零。[验收](04-heap-retention/results/acceptance.md) |

## 并发正确性与故障诊断

| 顺序 | 研究问题 | 对照与证据 |
| --- | --- | --- |
| [05 Java 内存模型与安全发布](05-safe-publication/README.md) | 看到就绪标记后，能否读到写线程已填好的数据？ | 已验收。正式四轮合计 8,388,608 次观察，两组就绪样本均读到 42。普通组零旧值仅描述实跑。[验收](05-safe-publication/results/acceptance.md) |
| [06 并发计数与丢失更新](06-atomic-counter/README.md) | 为什么线程看得到共享计数，更新仍可能丢失？ | 已验收。每组完成 400,000 次更新时，`volatile count++` 四轮均出现丢失，原子组四轮均完整。[验收](06-atomic-counter/results/acceptance.md) |
| [07 线程池复用与请求上下文](07-threadlocal-cleanup/README.md) | 上一项任务退出后，工作线程上的上下文会怎样？ | 已验收。同一工作线程在基线组继续读到 A 的值，`finally` 清理组读到 `null`。[验收](07-threadlocal-cleanup/results/acceptance.md) |
| [08 异步超时与工作线程占用](08-future-timeout/README.md) | 调用方超时后，工作线程何时可以接下一项任务？ | 已验收。`orTimeout()` 完成 Future 时 A 仍占用线程、B 仍在队列。放行 A 后 B 才启动。[验收](08-future-timeout/results/acceptance.md) |
| [09 锁顺序与死锁诊断](09-lock-order/README.md) | 怎样从线程现场找出持锁等待环？ | 已验收。相反顺序四轮均诊断出死锁；一致顺序四轮均捕捉到单向等待，放行后两线程完成。[验收](09-lock-order/results/acceptance.md) |
| [10 虚拟线程的并发容量](10-virtual-thread-capacity/README.md) | 同一回环负载下最先遇到线程、FD 还是服务端限制？ | 已验收。万级虚拟组全部完成，平台组在 4,069–4,071 个在途请求触及原生线程限制。[验收](10-virtual-thread-capacity/results/acceptance.md) |
| [11 安全发布与 C2 自旋](11-safe-publication-c2/README.md) | 旧载荷和自旋超时分别如何从实际机器码解释？ | 已验收。普通组复现旧载荷与自旋超时，volatile 组命中 acquire/release 访问。[验收](11-safe-publication-c2/results/acceptance.md) |

## 共享环境

方向预留宿主机端口段 13500–13599。首题在 Darwin arm64 上使用 Eclipse Temurin 21.0.10+7，通过 `java` 和 `javac` 运行，使用实验目录下的 `.lab-data/` 保存临时文件。首题无需容器或监听端口。

02 使用同一 JDK 与回环地址 `127.0.0.1:13520`，下游进程和 JFR 临时录制均随本题 `down` 清理。

04 使用原生 JVM 和本地管道。堆转储、解析器依赖和临时文件都保存在实验目录的 `.lab-data/`，由 `down` 清理。
