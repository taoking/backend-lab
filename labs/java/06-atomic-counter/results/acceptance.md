# Java 06 · 并发计数 · 统筹验收

统筹者 `java-06-coordinator`，2026-12-02。设计 `70a0fc3`、实施 `6ffab94`、独立审核 `ad787c8`。

decision PASS

sha256 e6f4cc33d7a07ea279e4e240ea9d27f8464b5e2bed1dfe154a90457a044024c6

| 质量门禁 | 依据 |
| --- | --- |
| 1 选题与假设 | 用户确认 05 至 09 依序实施，采用纯 Java 和 JDK 21。[预注册设计](../design.md) |
| 2 环境版本 | Darwin arm64、Temurin `21.0.10+7-LTS`，各组以相同 JVM 参数运行。[实施环境](executor-01/environment.txt) · [独立环境](auditor-01/environment.txt) |
| 3 实现与入口 | 五步入口及其参数已由作者和审核员执行。[运行命令](../README.md) |
| 4 预期判据 | 每组 4 × 100,000 次更新；原子组严格等于 400,000，基线计数由调度决定。 [设计](../design.md) |
| 5 原始证据 | 四轮共八个分组，每组完成 400,000 次更新，原始计数、字节码与复算均可追溯。[实施字节码](executor-01/bytecode.txt) [实施首跑](executor-01/fresh.txt) · [独立首跑](auditor-01/fresh.txt) |
| 6 原理 | 字段自增由字段读、加法、字段写组成，可以交错覆盖；原子 API 覆盖整个读改写。 [实验文档](../README.md) |
| 7 变量控制 | 相同初值、四个工作线程、固定更新量和放行条件；只改变更新方式，每组新 JVM。[独立审核](audit-01.md) |
| 8 边界 | 基线差额受调度影响。`javap -c` 展示 class 文件指令，未对 JIT 机器码或性能排序作结论。 |
| 9 独立静态审查 | 检查线程内计数、终态汇总、预置工作量及两种更新的实际字节码。 [独立审核](audit-01.md) |
| 10 干净复跑与清理 | 两位操作者各从空环境和复位环境跑完，PID 互异；统筹者确认无实验 JVM 与临时目录残留。 [实施清理](executor-01/cleanup.txt) · [独立清理](auditor-01/cleanup.txt) |
| 11 工程与面试 | 将可见性与复合更新的原子性对应到共享计数器的选型。 [实验文档](../README.md#面试要点) |

四轮中，`volatile count++` 丢失 100,266～137,561 次更新，`AtomicInteger.incrementAndGet()` 四轮均保留全部 400,000 次。频次随调度变化。[实施复位](executor-01/after-reset.txt) · [独立复位](auditor-01/after-reset.txt)
