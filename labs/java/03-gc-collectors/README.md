# Java 03 · Parallel、G1 与分代 ZGC

同一批分配任务中，**分代 ZGC 的全局停顿最短，Parallel 的吞吐最高，批次耗时的排序还会变**。这个实验从引用可达性讲起，再用三组真实日志解释三个现象为何能同时发生。 [预注册设计](design.md) · [正式首跑](results/executor-02/fresh.txt) · [正式复位](results/executor-02/after-reset.txt)

## 先认识回收过程

Java 对象从 GC Roots 出发依然能沿引用访问时，就要继续保留。线程栈中的引用和类的静态引用都可以构成可达路径。本题四个线程各维护两个引用环。把某个槽位的引用替换掉之后，旧数组失去实验中最后一条强引用，成为可回收对象。对象何时被回收，由收集器和当时的堆状态决定。 [负载实现](GcCollectorsLab.java) · [Java 04 引用链实测](../04-heap-retention/README.md)

```text
实验保留的引用
  ├─ 每线程 64 个短寿命槽   → 普通数组很快被后续写入替换
  └─ 每线程 8,192 个长寿命槽 → 每 64 次分配才更新一个槽
                              四个线程合计保留 128 MiB 长寿命数组载荷
```

- **分代**。频繁创建的对象往往很快变得不可达。收集器可以更频繁地处理年轻代，存活较久的对象则可能晋升到老年代。只处理年轻代时，收集器还得找到老年代中指向年轻代的引用，这类引用可以用写屏障和记忆集记录。
- **暂停（STW）**。在某些阶段，JVM 暂停执行 Java 应用线程以获得稳定的对象或引用视图。一次暂停影响的是当时所有应用线程。
- **并行与并发**。多条 GC 工作线程同时分担回收是并行。GC 与应用线程在同一时间段都继续工作是并发。一次暂停内部可以有并行工作，一个并发回收周期里也可以有短暂停顿。 [HotSpot 收集器概览](https://docs.oracle.com/en/java/javase/21/gctuning/available-collectors.html) · [G1 回收周期](https://docs.oracle.com/en/java/javase/21/gctuning/garbage-first-g1-garbage-collector1.html) · [分代 ZGC 设计](https://openjdk.org/jeps/439)

## 环境配置

实测平台为 Darwin arm64、Temurin `21.0.10+7-LTS`、Python 3.14.6。需要 JDK 的 `java`、`javac` 和 Python 3.9 以上标准库。脚本优先使用 `JAVA_HOME`，macOS 未设置时用 `/usr/libexec/java_home -v 21` 定位，其他平台从 `PATH` 查找。实验使用原生 JVM，无外部库、容器和监听端口。 [实测环境](results/executor-02/environment.txt)

| 固定项 | 参数 |
| --- | --- |
| 堆预算 | `-Xms512m -Xmx512m` |
| JVM 处理器提示 | `-XX:ActiveProcessorCount=4`，宿主机有 10 个逻辑 CPU |
| 工作线程 | 4 个 |
| 预热 | 每线程 128 批，每批 4,096 个数组 |
| 正式测量 | 每线程 256 批，总计 1,024 批、4,194,304 个数组、16 GiB 数组内容 |

三组各自启动新 JVM。唯一改变的是收集器选项。GC 工作线程数、分代容量和回收策略采用各收集器的默认行为。所有组使用相同的 HotSpot 日志选项，启动探针和实际负载都读回运行时标志。在 JDK 21，同用 `-XX:+UseZGC` 与 `-XX:+ZGenerational` 才是本实验的分代 ZGC 组。 [设计选项](design.md#固定环境与唯一变量) · [JDK 21 分代 ZGC 发布说明](https://www.oracle.com/java/technologies/javase/21-relnote-issues.html)

## 测试代码

- [GcCollectorsLab.java](GcCollectorsLab.java) 预填引用环，用实际数组写入模拟短寿命和长寿命对象。每次分配触碰首尾字节，测量结束后校验两个环的内容、工作量和校验值。全程由 JVM 决定何时触发 GC。
- [run.sh](run.sh) 调用 [run.py](run.py) 完成编译、启动探针、确定性种子、顺序实验、日志聚合及清理。每次负载运行的完整 stdout 临时放在 `.lab-data/runs/`。运行输出会给出相对路径，便于在 `reset` 或 `down` 前检查完整日志。

## 运行命令

在 `labs/java/03-gc-collectors` 执行三套对照，轮换三种收集器的位置。

```sh
./run.sh up
./run.sh seed
./run.sh run g1 parallel zgc
./run.sh run parallel zgc g1
./run.sh reset
./run.sh seed
./run.sh run zgc g1 parallel
./run.sh down
```

`up` 编译并核验三种选项能真正启动测试类。`reset` 清理输入和临时 stdout，保留编译产物。`down` 清理本题临时目录。要保留完整 stdout，可以先将需要的文本另存。阅读每轮的 `COMMAND`、`WINDOW`、`TOTAL`、`BATCH_NS` 和 `SUMMARY`，可以从配置一路复算到结果。 [首跑命令与输出](results/executor-02/fresh.txt) · [复位命令与输出](results/executor-02/after-reset.txt) · [清理记录](results/executor-02/cleanup.txt)

## 预期现象

Parallel 可能以较高吞吐完成固定工作，同时在较重的回收中产生更长停顿。G1 的并发标记与分区回收给出基线。分代 ZGC 预期会得到更短的全局暂停，CPU 成本、批次耗时和吞吐的相对顺序交给实测。 [预注册预期](design.md#预期证伪和限制)

## 真实运行结果

2026-12-02 实施轮次共 9 个正式负载 JVM，三种收集器各 3 次。每臂都完成相同工作量，终态校验值均为 `f8c8ce392df9c401`。每臂四个工作线程共采集 1,024 个批次耗时，九个 JVM 合计 9,216 个。各停顿、分配停滞和批次耗时行，均在清理前以另一套规则和完整 stdout 逐项核对过。 [完整性复算](results/executor-02/verification.txt)

表中为 **三次运行各自统计值的中位数 [最小值, 最大值]**。例如 GC P99 先对一个 JVM 的停顿样本计算，再汇报三个 JVM 的 P99 中位数和范围。

| 指标 | G1 | Parallel | 分代 ZGC |
| --- | ---: | ---: | ---: |
| 数组载荷吞吐（GiB/s）↑ | 61.68 [59.19, 61.72] | **69.91 [64.36, 71.15]** | 58.25 [57.95, 58.53] |
| 进程 CPU（ms/千次分配）↓ | 0.242 [0.242, 0.248] | **0.206 [0.206, 0.216]** | 0.285 [0.281, 0.286] |
| 应用批次 P99（ms）↓ | 2.30 [2.22, 2.53] | **1.70 [1.50, 3.03]** | 4.47 [4.00, 4.56] |
| 全局停顿次数 | 70 [69, 71] | 103 [103, 103] | 266 [257, 268] |
| 全局停顿 P50（ms）↓ | 1.249 [1.228, 1.250] | 0.416 [0.410, 0.446] | **0.001 [0.001, 0.002]** |
| 全局停顿 P99（ms）↓ | 1.606 [1.523, 1.862] | 0.900 [0.652, 2.080] | **0.003 [0.003, 0.005]** |
| 单次最长全局停顿（ms）↓ | 1.606 [1.523, 1.862] | 6.239 [6.149, 6.681] | **0.003 [0.003, 0.017]** |
| 单个 JVM 全局停顿总和（ms）↓ | 76.279 [75.848, 80.912] | 48.021 [47.060, 60.655] | **0.394 [0.382, 0.435]** |
| `Allocation Stall` 事件数 | 0 | 0 | 450 [444, 466] |
| 单次最长 `Allocation Stall`（ms） | 无记录 | 无记录 | 3.231 [3.008, 3.942] |

原始值保留在每个 JVM 的 `SUMMARY`。复位时 Parallel 的吞吐依然高于 G1，但批次 P99 从前两次的 1.50–1.70 ms 升至 3.03 ms，G1 同轮为 2.22 ms。三次 Parallel 都出现了一次约 6 ms 的 Full GC。分代 ZGC 的全局停顿很短，同时每次都记录到 444–466 个分配线程等待事件。首轮的分代 ZGC 统计漏掉了 Minor 的小写前缀，本表使用修复后重新完成的全部三套数据。 [首跑](results/executor-02/fresh.txt) · [复位](results/executor-02/after-reset.txt) · [首轮失败诊断](results/executor-01/diagnosis.md)

### 从原始数值算出吞吐、P99 和 CPU

1. **吞吐**。第一套 Parallel 的 `wall_ns=224862500` 即 0.2248625 秒，`16 GiB ÷ 0.2248625 s ≈ 71.15 GiB/s`。这里的 GiB/s 是分配的数组内容量，计算时未计数组对象头，也不表示读写磁盘的速度。
2. **CPU**。同轮 `cpu_ns=862677000` 即 862.677 ms，除以 4,194,304 再乘 1,000，约 0.206 ms/千次分配。多个线程可同时消耗 CPU，所以进程 CPU 时间可以比墙钟长。该值合计应用、GC、JIT 等线程，无法单靠这个数值拆出 GC 独立成本。
3. **P99**。升序排列样本，取第 `ceil(0.99 × 样本数)` 个。在同轮 Parallel，103 次全局停顿的 P99 取第 102 个，为 0.652 ms。最长 6.239 ms 排第 103，所以还要看最大值。应用批次 P99 则将 1,024 个批次耗时从小到大排列取第 1,014 个。G1 的停顿样本少于 100，按同样公式其单 JVM 停顿 P99 等于最大值。 [Parallel 首跑原始行与计算输入](results/executor-02/fresh.txt#L173)

### 测量口径

JVM 将 `WINDOW start` 与 `WINDOW end` 写入与 GC 统一日志同一 stdout。统计取两条标记之间结束并输出的停顿行。墙钟和 CPU 另在启动门闩放行前与所有任务完成后采样。标记与采样间有少量指令开销，停顿窗口采用日志顺序，时间装饰器显示到毫秒。

G1 和 Parallel 统计 `[gc]` 下的顶层 `Pause` 结束行，分代 ZGC 统计 `[gc,phases]` 下 `y:`、`Y:`、`O:` 的具体 `Pause` 阶段。日志中的回收周期总耗时另留样例。三组都采集同一标签下的 `Allocation Stall`，因此 G1 和 Parallel 的 0 表示该类日志行没有出现。各组的其他等待方式可能落在全局停顿、批次时长或未被该关键字覆盖的路径中。所有批次样本在 `WINDOW end` 之后写出。 [统计实现](run.py) · [原始行与归档的逐项核对](results/executor-02/verification.txt)

## 原理分析

下面是三种收集器的一段典型执行顺序，方括号是应用整体暂停。每行是机制示意，图中宽度不对应时长。

```text
Parallel  应用运行 → [多个 GC 线程完成年轻代回收] → 应用继续
                    老年代需要 Full GC 时 → [全堆整理] → 应用继续

G1        应用运行 → [年轻代回收并启动标记] → 应用 + 并发标记
                    → [Remark] → 并发工作 → [Cleanup] → 后续 [Mixed 回收]

分代 ZGC  应用运行 → [启动标记] → 应用 + 并发标记 → [结束标记]
                    → [开始搬迁] → 应用 + 并发搬迁
                    分配空间一时不足时，申请内存的线程可能单独等待
```

### Parallel 在一次暂停里让多个 GC 线程工作

年轻代回收时，GC 线程并行搬迁存活对象，应用线程暂停。比较常见的触发是当前分配遇到年轻代空间不足，日志写成 `Allocation Failure`。存活对象会在年轻代内部转移或进入老年代。本实验中，单次年轻代回收较短，但长寿命环持续轮换，日志显示后续多次年轻代回收结束后的堆占用逐渐上升。一次 Full GC 处理更大范围，第一次正式 Parallel 运行的日志如下。 [Parallel 首跑原始行](results/executor-02/fresh.txt#L171) · [HotSpot 收集器概览](https://docs.oracle.com/en/java/javase/21/gctuning/available-collectors.html)

```text
[0.253s][info][gc       ] GC(105) Pause Full (Ergonomics) 506M->131M(507M) 6.239ms
```

`506M->131M(507M)` 读作该事件前后的堆占用和这条日志报告的容量。实际堆配置上限仍由另列的 `MaxHeapSize` 验证。6.239 ms 是这一条回收的持续时间。每次运行大量年轻代回收配合一个 Full GC，让 Parallel 同时出现较高吞吐和少量较长暂停。 [三次正式 Parallel 的原始输出](results/executor-02/fresh.txt) · [复位输出](results/executor-02/after-reset.txt)

### G1 先并发标记，再挑选值得回收的区域

G1 把堆切成 region，本机启动日志报告 1 MiB 一个。年轻代和老年代各占一组区域。并发标记帮助估算哪些老年代区域垃圾多，后续 Mixed 回收可以一起处理年轻区域和选定的老区域。搬迁当前回收集合中的存活对象要暂停应用，避免应用使用正在转移的对象。第一套 G1 的同一轮有以下日志。 [G1 启动与周期日志](results/executor-02/fresh.txt#L60) · [JDK 21 G1 回收阶段](https://docs.oracle.com/en/java/javase/21/gctuning/garbage-first-g1-garbage-collector1.html)

```text
[0.339s][info ][gc       ] GC(58) Pause Remark 361M->248M(512M) 0.217ms
[0.343s][info ][gc       ] GC(58) Pause Cleanup 250M->250M(512M) 0.035ms
[0.344s][info ][gc       ] GC(58) Concurrent Mark Cycle 12.871ms
[0.351s][info ][gc       ] GC(63) Pause Young (Mixed) (G1 Evacuation Pause) 439M->156M(512M) 1.278ms
```

`Remark` 收尾确认标记结果，`Cleanup` 完成周期末尾的短暂停操作，随后记录并发标记周期整体 12.871 ms。后续 GC(63) 的 1.278 ms 属于另一次 Mixed 暂停。两条短暂停和后续 Mixed 可各自入样，周期汇总用于理解整个过程历时。

### 分代 ZGC 把标记和搬迁的主要工作放在并发阶段

分代 ZGC 可以分别处理年轻代和老年代。年轻对象通常回收得更频繁。HotSpot 在对象引用里带上 GC 元数据，并在读写引用时使用屏障，使 GC 并发标记、搬迁时应用仍可取得正确的对象引用。这里的屏障是 JVM 插入到访问路径里的检查与维护操作。装载屏障帮助识别和修正搬迁后的引用，存储屏障参与记录跨代引用和标记维护。 [分代 ZGC 设计](https://openjdk.org/jeps/439)

```text
[0.210s][info][gc,phases] GC(44) y: Pause Mark Start 0.001ms
[0.211s][info][gc,phases] GC(44) y: Concurrent Mark 0.871ms
[0.212s][info][gc       ] Allocation Stall (pool-1-thread-2) 0.075ms
```

`y:` 对应 Minor 年轻代周期，`Y:` 与 `O:` 是 Major 周期的年轻代和老年代。上面第一行是 1 μs 的全局暂停，第二行是 0.871 ms 的并发标记，第三行是一个申请空间的工作线程等待 0.075 ms。多个线程的等待可能重叠，同一窗口四个线程都能各自产生一条记录。分代 ZGC 在 512 MiB 总堆下边运行边回收，快速分配消耗可用空间时，部分线程会等可分配的内存。即使所有应用线程几乎不需要一起暂停，一个工作批次仍可能累计多次等待，这个等待路径可以拉长批次耗时，本轮同时观察到最低的全局停顿 P99 和最高的批次 P99。要把某个批次的耗时归因到特定等待，还需关联线程时间线。 [分代 ZGC 原始日志](results/executor-02/fresh.txt#L287) · [JDK 21 GC 源码](https://github.com/openjdk/jdk21u/blob/jdk-21.0.10%2B7/src/hotspot/share/gc/z/zGeneration.cpp) · [JDK 21 ZGC 堆配置](https://docs.oracle.com/en/java/javase/21/gctuning/z-garbage-collector2.html)

### 用这些指标判断生产取舍

- **吞吐和预算**。业务主要关心单位时间完成多少工作，可以把吞吐与 CPU 一起看。此处 Parallel 三次吞吐最高且单位工作 CPU 最低，但最长暂停达到 6.149–6.681 ms。 [实测首跑](results/executor-02/fresh.txt) · [实测复位](results/executor-02/after-reset.txt)
- **请求时延**。要求尾延迟时，同时观察应用端 P99/P999、GC 全局停顿、分配等待以及堆余量。把分配压力和 CPU 配额换成真实业务条件后，结论可能变化。这里的 1,024 个本地工作批次只包含固定分配和引用写入。 [采样口径](design.md#负载与测量)
- **复现边界**。每次正式测量约 0.22–0.28 秒，收集器策略和回收序列会随分配率、存活集和宿主机调度变动。宿主机有背景进程，两次快照中的 5 个其他容器保持同一集合。处理器提示属于 JVM 参数，系统仍可调度更多线程。CPU 成本包括日志和 JVM 辅助线程，日志落盘也可能影响绝对吞吐。 [环境快照](results/executor-02/environment.txt) · [结束快照](results/executor-02/cleanup.txt)

## 面试要点

- **并行回收与并发回收有什么区别？** Parallel 的多个 GC 线程可以在同一次全局暂停中并行工作。G1、分代 ZGC 的某些阶段允许 GC 和应用并发推进，日志分别出现 `Concurrent Mark Cycle` 与 `Concurrent Mark`。 [G1、Parallel 和分代 ZGC 首跑](results/executor-02/fresh.txt)
- **为何最低的 GC 暂停没有带来最低的应用耗时？** 全局暂停和单线程分配等待会以不同方式影响业务，本次分代 ZGC 的 444–466 个分配等待事件与较高的批次 P99 需要一起读。 [分代 ZGC 日志示例](results/executor-02/fresh.txt#L287) · [复位汇总](results/executor-02/after-reset.txt)
- **为什么有了 P99 还要看最大值？** 第一次 Parallel 有 103 个停顿样本，P99 为 0.652 ms，同时 Full GC 达到 6.239 ms。最大值和事件类型让少见的长暂停更容易被定位。 [首次 Parallel Full GC](results/executor-02/fresh.txt#L173)
- **换 GC 时应该怎样做比较？** 先固定 JDK 版本、堆预算与代表性负载，记录实际 GC 标志，再对比应用吞吐、尾延迟、全局停顿和每单位工作的 CPU 成本。 [预注册设计](design.md) · [三套实测完整性核对](results/executor-02/verification.txt)

## 独立交接

实施者 `java-03-executor`。实跑证据见 [环境](results/executor-02/environment.txt)、[首跑](results/executor-02/fresh.txt)、[复位](results/executor-02/after-reset.txt)、[逐项复算](results/executor-02/verification.txt) 和 [清理](results/executor-02/cleanup.txt)。首次漏计的现场保留于 [诊断](results/executor-01/diagnosis.md)。后续状态以 [Java 实验事件表](../plan.md#实验事件) 为准。
