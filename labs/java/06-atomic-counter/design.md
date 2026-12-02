# Java 06 · 并发计数与丢失更新

用户确认本题继安全发布后，比较 `volatile count++` 与 `AtomicInteger.incrementAndGet()`。设计者 `java-06-owner`。

## 实验问题与对照

并发线程都能看到共享变量的更新，为什么总计数仍可能少于成功执行的自增次数？基线用 `volatile int` 执行 `count++`，对照用 `AtomicInteger.incrementAndGet()`，两组只改变计数器的更新方式。固定 Temurin `21.0.10+7-LTS`、JVM 参数、4 个平台线程、每线程 100,000 次更新和共同放行点。计数初值均为 0，各组使用新 JVM，等待所有线程结束后读取最终计数。循环中不引入其他共享写入或锁。使用线程各自已完成次数核对总更新量。无容器、网络或外部库。

## 预期与复跑判据

- 报告每组 JVM 标识、每线程完成次数、总更新量、最终计数及差额。每组完成 400,000 次更新，对照组最终必须为 400,000。基线可能低于该数，差额允许波动。单次没有差额只说明这轮没有观察到丢失。在证据中同时保留相同与相反的观察。
- 用最小读改写时序图解释丢失更新及其与可见性的区别，并用 `javap -c` 对照拆解基线字段读写和原子类方法调用。字节码展示 Java 编译后的操作边界，CPU 指令实现不作结论。
- 实施者和审核员分别通过 `up / seed / run / reset / down` 进行空环境首跑和复位重跑，留存原始输出、实际 JVM 参数、不同 JVM 标识和清理记录。不采集性能排名。

[Java SE 21 语言规范 §17.4.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.4.5) · [AtomicInteger.incrementAndGet](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/atomic/AtomicInteger.html#incrementAndGet())
