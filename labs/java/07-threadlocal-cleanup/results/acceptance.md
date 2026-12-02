# Java 07 · 线程池上下文清理 · 统筹验收

统筹者 `java-07-coordinator`，2026-12-02。设计 `628495a`、实施 `e7e2e64`、独立审核 `8e99bf2`。

decision PASS

sha256 0bdc89ced470bb85a0e9784f79338654e4c788188a9a887eedec0e4e79f04631

| 质量门禁 | 依据 |
| --- | --- |
| 1 选题与假设 | 用户确认 05 至 09 依序实施，采用纯 Java 和 JDK 21。[预注册设计](../design.md) |
| 2 环境版本 | Darwin arm64、Temurin `21.0.10+7-LTS`，单工作线程执行器。[实施环境](executor-02/environment.txt) · [独立环境](auditor-01/environment.txt) |
| 3 实现与入口 | 五步入口及其参数已由作者和审核员执行。[运行命令](../README.md) |
| 4 预期判据 | A 的 Future 按预设异常结束，B 在同一工作线程首次读取上下文；基线预期读到请求标识，清理组预期为 `null`。 [设计](../design.md) |
| 5 原始证据 | 两批各完成首跑及复位，逐阶段记录 A 的异常、B 的首次读取与实际线程 ID。[独立复位](auditor-01/after-reset.txt) [实施首跑](executor-02/fresh.txt) · [独立首跑](auditor-01/fresh.txt) |
| 6 原理 | `ThreadLocal` 值由工作线程持有。任务异常由 `submit()` 的 Future 记录，工作线程继续服务后续任务。 [实验文档](../README.md) |
| 7 变量控制 | 两组使用相同任务、工作线程数、异常和顺序。只改变 A 的 `finally` 是否调用 `remove()`。 |
| 8 边界 | 合成标识与单线程执行器展示一次上下文串扰，长期堆保留属于另一测量问题。 |
| 9 独立静态审查 | 确认 Future 异常和 B 的成功；线程身份在各 JVM 内对照，正式批次与历史批次各自保留。 [独立审核](audit-01.md) |
| 10 干净复跑与清理 | 两位操作者均完成首跑与复位，核实关闭执行器、工作线程结束及各分组 JVM 退出；统筹者核实本题临时目录与 JVM 已释放。 [实施清理](executor-02/cleanup.txt) · [独立清理](auditor-01/cleanup.txt) |
| 11 工程与面试 | 在复用线程上设置请求上下文后，在同一线程的 `finally` 中清理。 [实验文档](../README.md#面试要点) |

正式四轮中，各组 A 和 B 均在同一工作线程。A 均以预设异常完成。基线 B 每次读到 `request-A-001`，对照 B 每次读到 `null`。历史首批 PID 提取缺项留档，修正后完整重跑。[实施诊断](executor-01/diagnosis.md) · [独立复位](auditor-01/after-reset.txt)
