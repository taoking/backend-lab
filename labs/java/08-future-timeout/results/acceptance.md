# Java 08 · 异步超时与线程占用 · 统筹验收

统筹者 `java-08-coordinator`，2026-12-02。设计 `1e8a516`、实施 `6c76c51`、独立审核 `5b3e1a5`。

decision PASS

sha256 9a4f0c3bada3710ad270129a85b64cf06cc93fd5946d72c3c0aa1798bdfafaa6

| 质量门禁 | 依据 |
| --- | --- |
| 1 选题与假设 | 用户确认 05 至 09 依序实施，采用纯 Java 和 JDK 21。[预注册设计](../design.md) |
| 2 环境版本 | Darwin arm64、Temurin `21.0.10+7-LTS`，单工作线程、容量为 1 的队列。[实施环境](executor-01/environment.txt) · [独立环境](auditor-01/environment.txt) |
| 3 实现与入口 | 五步入口及其参数已由作者和审核员执行。[运行命令](../README.md) |
| 4 预期判据 | 调用方等待超时与 Future 异常完成的观察不同；A 仍需等待放行，B 继续排队。 [设计](../design.md) |
| 5 原始证据 | 实现和独立两批各有首跑及复位，留存实际异常、Future、底层 A、队列 B 和单调时序。 [实施首跑](executor-01/fresh.txt) · [独立首跑](auditor-01/fresh.txt) |
| 6 原理 | `get` 的等待期限约束调用方，`orTimeout` 到期异常完成 Future；任务的闩锁和退出独立记录。 [实验文档](../README.md) |
| 7 变量控制 | A 先启动、B 入队，再按组设置 Future 超时。池配置、调用方等待上界和放行协议固定。 |
| 8 边界 | 本机受控单线程与闩锁任务。绝对毫秒值随调度和日志开销变化，核心判据是状态与顺序。 |
| 9 独立静态审查 | 复核真实队列元素、线程身份、异常原因、任务未中断及放行前后顺序。 [独立审核](audit-01.md) |
| 10 干净复跑与清理 | 作者和审核员各完成首跑与复位。工作线程终止、JVM 退出、目录清理均有原始证据；统筹者核对本题无残留。 [实施清理](executor-01/cleanup.txt) · [独立清理](auditor-01/cleanup.txt) |
| 11 工程与面试 | 排查超时后线程池仍饱和时，分别查 Future 完成、工作线程退出和队列状态。 [实验文档](../README.md#面试要点) |

四轮中，基线只发生调用方等待超时，放行后 A 的 Future 成功。对照在放行前已异常完成 Future；A 仍在运行且未中断，B 仍在队列。两组均在放行后由同一工作线程结束 A、再完成 B。[实施复位](executor-01/after-reset.txt) · [独立复位](auditor-01/after-reset.txt)
