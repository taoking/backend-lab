# Java 04 · 堆内存泄漏诊断

用户指定推进 Java 04，用纯 Java 对照有界缓存与持续保留对象的缓存。设计者 `java-04-owner`。

## 固定环境与输入

- 使用本机 Darwin arm64 的 Eclipse Temurin `21.0.10+7-LTS`，两个新 JVM 均使用 `-Xms64m -Xmx64m -XX:+UseG1GC -XX:ActiveProcessorCount=4`，开启 GC 日志。诊断命令使用同一 JDK 的 `jcmd`。记录实际版本、PID 与 JVM 启动时间。无需监听端口或容器。
- 单线程运行缓存负载，两组使用相同的静态 `LinkedHashMap`、相同的递增唯一键和同一个负载对象类型。每个负载对象持有一个独立 4096 字节数组。两组均从空缓存开始，共四批，每批写入 512 个新对象，写满一批后停住工作负载再采样。所有负载对象写入相同路径，采样时避免把它们保存在局部变量、诊断代码或工作线程栈中。
- 唯一变量是缓存最大条目。基线容量 128，逐出最早写入的条目。对照关闭容量上限，保持强引用。每批写入数、对象大小、等待方式、JVM、GC 及快照命令均相同。先跑有界组，再跑持续保留组。

## 诊断与证据

1. 每批完成后，显式执行 `jcmd <pid> GC.run`，记录对应 GC 日志，并用 `GC.heap_info` 记回收后全堆占用，用默认的 `GC.class_histogram` 记录目标类实例数与浅层字节。保留目标类原始行、触发命令和总量口径。若清空后直方图无目标类，记录命令成功与无匹配行两项证据。
2. 第四批诊断结束后，对两组均执行 `GC.heap_dump` 生成活对象快照。用 Apache NetBeans HPROF 读取库 `org.netbeans.modules:org-netbeans-lib-profiler:RELEASE240` 实际解析两个文件，记录目标类实例数、代表实例的对象 ID，以及真实引用链。链上应能核对目标对象、容器条目、目标 map、持有该 map 的静态字段及 GC Root。可用最近 GC Root 链结合反向引用字段或静态字段对象 ID 验证。链中的对象 ID、JVM 内部根类型允许随进程变化。库仅供离线诊断，用 Maven Central 的固定 URL 与 SHA-256 `109601804215ed64e8b03da96224e4bf782a2c4fb09afb5ab3249d1c6a4693ab` 校验，下载放本题临时目录。负载进程使用 JDK 自带组件。
3. 保存快照后，两组都清空缓存，执行同样的 GC 和诊断，记录目标类实例下降、堆占用变化及退出。清空后的同实例观测用于检查此前目标对象由缓存持续保留。

| 检查点 | 有界缓存预期实例数 | 持续保留组预期实例数 |
| --- | ---: | ---: |
| 第 1 批后 GC | 128 | 512 |
| 第 2 批后 GC | 128 | 1024 |
| 第 3 批后 GC | 128 | 1536 |
| 第 4 批后 GC 及堆快照 | 128 | 2048 |
| 清空后 GC | 0 | 0 |

严格核对每批输入量、缓存条目、回收后目标实例数、两份快照解析数量和静态保留链。如果计数趋势或引用链与预期不同，保留结果并诊断。应用计数与诊断工具结果各自留证。比较实际 GC 后堆总量，允许浮动。直方图浅层字节、模型数组载荷与全堆占用分别报告。结论覆盖合成强引用保留场景，诊断耗时和堆容量均取自本地合成负载。

## 运行与复核

- 提供 `up / seed / run / reset / down`。空环境首跑与复位重跑各完成两组。各组新 JVM，采样期间负载停在同一批次，用可靠握手确认阶段。限制等待时间，异常时收尾。仅向本题启动的进程发起诊断和清理。
- JDK、原始文本诊断和清理记录归档。二进制 HPROF、诊断库、解析器临时文件与编译产物均位于本题 `.lab-data/`，`down` 后核验无本题进程或临时文件。实施者和审核员各自从干净环境首跑和复位，审核记录与实施者不同的 JVM 标识。
- [JDK 21 jcmd](https://docs.oracle.com/en/java/javase/21/docs/specs/man/jcmd.html) · [Java 21 内存泄漏排查](https://docs.oracle.com/en/java/javase/21/troubleshoot/troubleshooting-memory-leaks.html) · [NetBeans 堆快照 API](https://github.com/apache/netbeans/blob/master/profiler/lib.profiler/src/org/netbeans/lib/profiler/heap/Heap.java)
