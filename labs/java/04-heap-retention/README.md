# Java 04 · 堆内存泄漏诊断

缓存不断写入新键时，可以用回收后存活量识别持续保留，再用堆转储定位持有者。本题比较有界缓存和持续保留对象的缓存。[预注册设计](design.md)

## 环境配置

正式实测使用 Darwin 27.3.0 arm64、Eclipse Temurin `21.0.10+7-LTS`、Python 3.14.6。两组负载 JVM 均使用 `-Xms64m -Xmx64m -XX:+UseG1GC -XX:ActiveProcessorCount=4`，由同一 JDK 的 `jcmd` 采样。实验直接在本机运行，无监听端口和容器。[实测环境](results/executor-02/environment.txt)

准备同版本 JDK 21、Python 3 和 `curl`。入口优先读取 `JAVA_HOME`，macOS 上未设置时用 `/usr/libexec/java_home -v 21` 解析。首次 `up` 从 Maven Central 下载并校验设计锁定的 NetBeans HPROF 读取库。该库仅用于离线解析。依赖、编译产物、GC 日志、转储及解析器缓存都位于本题的 `.lab-data/`，仓库保存文本证据。[首次启动与校验](results/executor-02/fresh.txt#L1) · [NetBeans Heap API](https://github.com/apache/netbeans/blob/release240/profiler/lib.profiler/src/org/netbeans/lib/profiler/heap/Heap.java)

## 测试代码

- [HeapRetentionLab.java](HeapRetentionLab.java) 用静态 `LinkedHashMap` 单线程写入递增唯一键。两组都从空缓存开始，四批各写入 512 个对象，每个对象持有独立的 4096 字节数组。有界组超过 128 条时逐出最早写入项，持续保留组容量参数为 `0`。
- [run.py](run.py) 为每组启动独立 JVM。负载返回批次完成标记后停在标准输入等待，批次函数已返回。驱动程序读取应用计数，再用 `GC.run`、`GC.heap_info` 与 `GC.class_histogram` 分别采样。第四批后执行 `GC.heap_dump`，随后清空缓存，并在同一个 JVM 中重做三项诊断。
- [HeapDumpReader.java](HeapDumpReader.java) 从实际转储读取负载类实例数，沿静态字段 `CACHE`、链表头和条目值定位代表实例。它再从静态字段定义对象追到实际标记的 GC Root，打印每条引用边的字段和对象 ID。

## 运行命令

在 `labs/java/04-heap-retention` 执行。需要留存输出时，可把各步重定向到同目录下的自选日志文件。

```sh
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

`up` 严格编译源码并用同一管道握手确认负载可启动和停止。每次 `run` 先执行有界组，再执行持续保留组。若要改变输入规模，可在 `seed` 后编辑 `.lab-data/seed.txt` 的三个正整数，依次为有界组容量、每批对象数、批数。`reset` 清除两组转储、运行日志和种子，保留编译产物与依赖。`down` 删除本题临时目录。

## 预期现象

有界缓存从第一批起每次回收后均有 128 个目标实例。持续保留组每批增加 512 个实例，第四批达到 2048。清空缓存并回收后，两组目标实例均降为 0。第四批的堆转储应与当时的类直方图计数一致，并包含可追到 GC Root 的静态缓存引用链。[预期判据](design.md#诊断与证据)

## 真实运行结果

2026-12-02 的首跑和复位重跑均在新建负载 JVM 中执行，合计 4 个负载 JVM、20 次观察和 4 份堆转储。两轮各组结果一致。[空环境首跑](results/executor-02/fresh.txt) · [复位重跑](results/executor-02/after-reset.txt) · [复算记录](results/executor-02/verification.txt)

| 回收后检查点 | 有界实例数 | 持续保留实例数 | 有界全堆已用（KiB） | 持续保留全堆已用（KiB） |
| --- | ---: | ---: | ---: | ---: |
| 第 1 批 | 128 | 512 | 2035 | 3621 |
| 第 2 批 | 128 | 1024 | 2035 | 5759 |
| 第 3 批 | 128 | 1536 | 2035 | 7889 |
| 第 4 批 | 128 | 2048 | 2035 | 10035 |
| 清空 | 0 | 0 | 1512 | 1527 |

第四批的转储解析分别得到 128 和 2048 个目标实例。两组代表实例的数组长度均为 4096 字节。原始边的对象 ID 对接后，路径如下。[有界转储输出](results/executor-02/fresh.txt#L84) · [持续保留转储输出](results/executor-02/fresh.txt#L195)

```text
GC Root java.lang.Class（sticky class）
  └─ appClass → 应用类对象
     └─ HeapRetentionLab.CACHE → LinkedHashMap
        └─ head → LinkedHashMap$Entry
           └─ value → HeapRetentionLab$Payload
```

清空后两组直方图都执行成功且目标类行消失。`down` 后临时目录已移除，5 个记录的 JVM 进程均已退出，包含就绪探针与四个负载 JVM。首轮采集的并发写入冲突另存失败诊断，本表取自恢复单写者后的 `executor-02`。[清理检查](results/executor-02/cleanup.txt) · [首轮失败诊断](results/executor-01/diagnosis.md)

## 原理分析

持续保留组每批都留下可从静态缓存到达的对象，因此 Full GC 后仍然按写入批次累积。两组在清空缓存后目标类都归零，支持缓存引用导致存活的解释。在这个受控场景，类直方图给出增长类型和计数，实际转储给出保留路径。[G1 日志与诊断输出](results/executor-02/fresh.txt)

第四批目标类的浅层字节为有界组 2048 和持续保留组 32768。每份转储还验证了代表实例的数组长度，按输入模型计算，对应的数组内容为 512 KiB 和 8 MiB。`GC.heap_info` 的全堆已用还包含对象头、数组头、缓存节点、键、其他应用与运行时对象。三种数值各有口径。G1 日志显示 `GC.run`、检查活对象的类直方图和堆转储都触发了 Full GC，诊断动作本身会影响停顿和堆状态。本实验只验证固定版本、固定堆及合成强引用场景，采样结果的时间尺度为受控批次。[原始 GC 与样本](results/executor-02/fresh.txt) · [JDK 21 jcmd](https://docs.oracle.com/en/java/javase/21/docs/specs/man/jcmd.html)

## 面试要点

- **如何排查缓存导致的堆内存增长？** 在可比的回收后检查点观察目标类实例数，再从堆转储追到把对象保持为可达的引用链。本题还用清空后的回收确认目标实例降到 0。[诊断与清空](results/executor-02/fresh.txt#L194)
- **Full GC 后对象为什么仍然存活？** 代表负载对象仍通过静态 `CACHE`、链表头和条目的 `value` 字段被持有，路径可以追到转储中的 GC Root。[真实引用边](results/executor-02/fresh.txt#L200)
- **如何解释直方图只显示 32768 字节？** 这一行统计的是 2048 个负载包装对象的浅层大小。数值需与数组内容和全堆已用分别阅读。[第四批对照](results/executor-02/fresh.txt#L181)
