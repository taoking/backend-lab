# Java 03 独立审核

审核员 java-03-auditor，2026-12-02。审查提交为 ec8648a，同分支独立复跑。预注册设计为 80c3533，早期漏计证据为 e629095。

decision PASS

## 静态审查

| 检查项 | 复核结果 |
| --- | --- |
| 单一对照变量 | 运行入口固定同一 Temurin 版本、512 MiB 初始和最大堆、处理器提示 4、相同日志选项与输入。清理注入 JVM 选项的环境变量。只有收集器参数不同，启动探针与每个实际运行 JVM 均读取 HotSpot 参数核对。 [参数和启动探针](../run.py) |
| 固定工作与窗口 | 四个线程各自构造长寿命和短寿命引用环，先预填，再预热 128 批。同一门闩放行 256 批。实际分配、保留槽位数量及数组两端的值有校验。主线程在所有任务完成后取 CPU 与墙钟增量。在窗口结束后写出批次耗时，批次计时覆盖分配与引用写入。 [负载与校验](../GcCollectorsLab.java#L62) |
| 停顿与等待统计 | G1、Parallel 计 [gc] 完成的顶层 Pause。分代 ZGC 计 [gc,phases] 中的 y:、Y:、O: Pause。并发周期和 Allocation Stall 独立分类。用 stdout 标记界定完成行，和应用测量边界存在日志写入差值。G1 与 Parallel 的零只说明该日志关键词未出现。 [统计口径](../README.md#测量口径) · [首轮漏计诊断](executor-01/diagnosis.md) |
| 原理及适用范围 | 复核 G1 的 Remark、Cleanup、Concurrent Mark Cycle 与 Mixed 日志，Parallel 的 Young 与 Full GC，以及分代 ZGC 的暂停、并发阶段和线程等待。对照 JDK 21 文档和同版本实现。文档将全局暂停、分配等待和批次 P99 分开，并明确进程 CPU 还包括应用与 JIT 等线程，单靠这些日志无法给一个批次的耗时做因果归因。 [实验原理](../README.md#原理分析) · [JDK 21 G1](https://docs.oracle.com/en/java/javase/21/gctuning/garbage-first-g1-garbage-collector1.html) · [JDK 21 ZGC](https://docs.oracle.com/en/java/javase/21/gctuning/z-garbage-collector2.html) · [固定版本 ZGC 源码](https://github.com/openjdk/jdk21u/blob/jdk-21.0.10%2B7/src/hotspot/share/gc/z/zGeneration.cpp) |

## 独立复跑与复算

实验前确认无本题临时目录、JVM、lab-java 容器、网络、卷及指定端口段 TCP 监听。独立按 up → seed → run g1 parallel zgc → run parallel zgc g1 → reset → seed → run zgc g1 parallel → down 执行。首跑六臂与复位三臂全部成功，在 reset 和 down 删除临时原始输出前分别复算。 [审核环境](auditor-01/environment.txt) · [空环境首跑](auditor-01/fresh.txt) · [复位重跑](auditor-01/after-reset.txt)

独立复算脚本逐行核对九臂完整 stdout 与归档的停顿和等待事件，验证事件顺序及每个 JVM 的 1,024 个批次样本，另用十进制重算停顿 P50/P99、最大值、累计值、批次 P99、吞吐与单位工作 CPU。九臂均完成 4,194,304 次分配、16 GiB 数组内容，基于终态槽位独立算出的总校验值均为 f8c8ce392df9c401。实施和审核的 18 个负载 JVM 身份互不重合，各自的三个就绪探针也互不重合。审核三个分代 ZGC JVM 分别入样 260、261、267 个停顿，其中小写 y: 是 239、241、242 条。并发周期和分配等待未进入停顿分位数，G1 与 Parallel 的子阶段也未重复计数。 [独立复算程序](auditor-01/verify.py) · [核验输出](auditor-01/verification.txt) · [实施原始输出](executor-02/fresh.txt) · [实施复位](executor-02/after-reset.txt)

下表为审核三次运行各自统计值的中位数 [最小值, 最大值]。

| 指标 | G1 | Parallel | 分代 ZGC |
| --- | ---: | ---: | ---: |
| 数组载荷吞吐（GiB/s） | 61.118 [60.046, 62.814] | 65.330 [63.698, 73.389] | 55.633 [53.844, 58.242] |
| JVM 进程 CPU（ms/千次分配） | 0.245 [0.237, 0.247] | 0.210 [0.201, 0.215] | 0.282 [0.279, 0.284] |
| 应用批次 P99（ms） | 2.409 [2.281, 2.561] | 2.423 [1.230, 5.332] | 5.126 [4.866, 5.962] |
| 全局停顿 P99（ms） | 1.837 [1.623, 1.865] | 3.450 [0.532, 4.324] | 0.006 [0.003, 0.006] |
| 最大单次全局停顿（ms） | 1.837 [1.623, 1.865] | 8.603 [6.584, 9.369] | 0.013 [0.003, 0.024] |
| Allocation Stall 事件数 | 0 | 0 | 443 [403, 484] |
| 最长 Allocation Stall（ms） | 无记录 | 无记录 | 5.760 [3.603, 8.783] |

实施和审核六套对照均显示 Parallel 吞吐最高、单位工作 CPU 最低，分代 ZGC 的全局暂停 P99 和最大值均最小。批次 P99 的排序随运行变化。实施复位一套 G1 为 2.218 ms，优于 Parallel 的 3.034 ms。审核首套 G1、分代 ZGC、Parallel 分别为 2.409、5.126、5.332 ms。审核首套和复位中 Parallel 全局停顿 P99 也高于同套 G1。Parallel 的最大停顿在六套均高于 G1。数据覆盖固定约四百万次分配的短窗口，吞吐为数组内容速率，工作批次是本地负载。宿主机前后都有后台活动，五个外部运行容器的集合稳定，所记录的区间内无容器启动或退出事件。结果适用于本次堆配置、初始条件、JDK 与合成负载。 [审核首套及第二套](auditor-01/fresh.txt) · [审核复位](auditor-01/after-reset.txt) · [实施复位](executor-02/after-reset.txt) · [清理与后置快照](auditor-01/cleanup.txt)

down 完成后，12 个本题 JVM 均已退出，临时目录、lab-java 标签下容器、网络、卷与端口监听均为空。 [清理输出](auditor-01/cleanup.txt)
