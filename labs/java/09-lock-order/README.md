# Java 09 · 锁顺序与死锁诊断

两个线程都在等待时，怎样用线程转储判断它们能否继续执行？本题固定两条平台线程及两个对象监视器 L、R，只改变 B 的加锁顺序。[预注册设计](design.md)

## 环境配置

实测环境为 Darwin arm64、Eclipse Temurin `21.0.10+7-LTS`。每组启动独立 JVM，固定 `-Xms64m -Xmx64m -XX:+UseG1GC`，无需外部库、容器或监听端口。入口从 `JAVA_HOME/bin` 或 `PATH` 查找 Java，控制器从自身的 `java.home/bin` 选择同一套 `java` 和 `jcmd`。就绪探针通过同一控制管道核对进程 PID、运行时版本及监视器诊断能力，并成功执行 `jcmd <pid> VM.version`。[环境](results/executor-01/environment.txt) · [就绪与首跑](results/executor-01/fresh.txt)

## 测试代码

[LockOrderLab.java](LockOrderLab.java) 用一个任务体实现两层 `synchronized`。A 始终先 L 后 R。B 在基线组先 R 后 L，在对照组先 L 后 R。

1. A 持有 L 后通知主线程启动 B。A、B 都在持到第一把锁后等待同一个放行闩锁。
2. 基线组等到 A 持有 L、B 持有 R，并且二者都停在闩锁上。放行后，用 `ThreadMXBean` 观察两条监视器等待边并执行死锁检测，再用 `jcmd <pid> Thread.print -l` 采集此时的线程转储。
3. 对照组等到 B 已在等待 A 持有的 L。保持现场，用相同方式采集后再放行。A 离开临界区后 B 取得 L，两条线程都要执行完任务并退出。
4. [LockOrderControl.java](LockOrderControl.java) 记录每个命令和子进程退出状态，每次控制握手与诊断命令最多等待 10 秒。基线现场采完后，父进程请求回收实验 JVM。每组都使用守护平台线程，父进程退出导致控制管道收到 EOF 时，工作线程也随 JVM 退出。入口为编译与控制器进程树分别配置 30 秒、60 秒超时及 3 秒强制终止宽限。

## 运行命令

在本实验目录执行。macOS 可用 `/usr/libexec/java_home -v 21` 查找 `JAVA_HOME`，并需有支持 `-k` 选项的 `timeout`。

```sh
./run.sh up      # 编译并用实际 JVM、jcmd 探测就绪
./run.sh seed    # 写入固定的线程名称
./run.sh run     # 依次执行基线和对照，向标准输出写入诊断文本
./run.sh reset   # 移除输入种子，保留编译结果和已归档的输出
./run.sh seed
./run.sh run
./run.sh down    # 移除本题的 .lab-data
```

## 预期现象

基线放行后，A 等待 B 持有的 R，B 等待 A 持有的 L，`findDeadlockedThreads()` 应返回两个线程 ID。对照在放行前应观察到 B 等待 A 持有的 L，检测器应返回 `null`，放行后两条线程应完成。

## 真实运行结果

`java-09-executor` 于 2026-12-02 完成空环境首跑和复位重跑。两轮的等待方向、检测结果及任务完成数一致。

| 组别和采样时点 | 实测监视器等待边 | MXBean / jcmd | 完成数 |
| --- | --- | --- | ---: |
| 相反顺序，放行前 | 无。A 持有 L，B 持有 R，都在等闩锁 | MXBean 返回 `null` | 0 |
| 相反顺序，放行后 | A → R → B，B → L → A | MXBean 返回 `[20, 21]`，jcmd 报告 1 个 Java 层死锁 | 0 |
| 一致顺序，放行前 | B → L → A | MXBean 返回 `null`，jcmd 记录单向等待 | 0 |
| 一致顺序，放行后 | 两条线程已结束 | 均为 `TERMINATED`，均已 join | 2 |

原始日志保留各组 JVM 的命令、线程 ID、栈、监视器与拥有者。归档时去掉行末空白。[首跑](results/executor-01/fresh.txt) · [复位重跑](results/executor-01/after-reset.txt)

复算先从 MXBean 输出分别用锁标识匹配等待者和持有者，再从 jcmd 栈的 `waiting to lock` 与 `locked` 匹配对象地址，最后比对两者的等待方向。两轮复算均与上表一致。复位删除种子并保留编译结果，重新播种后输入哈希相同。`down` 后核对了控制器、工作 JVM 和 jcmd 共 13 个 PID，以及对应的附加套接字和 `.lab-data`，均已清理。[等待关系复算](results/executor-01/verification.txt) · [清理记录](results/executor-01/cleanup.txt)

## 原理分析

相反顺序允许两个线程各持一把锁，再等另一把锁，此时双方都无法走到释放第一把锁的位置。首轮基线转储中，A 等待的 R 地址 `0x00000001253a2f88` 与 B 持有的 R 一致，B 等待的 L 地址 `0x00000001253a24c8` 与 A 持有的 L 一致。两条边连成环。[首轮基线线程转储](results/executor-01/fresh.txt)

一致顺序下，B 等 L 时尚未持有 R。A 持有 L 并等待调用方放行，放行后能够取得 R 并退出临界区，B 随后获得 L。诊断时先用线程名和 Java 线程 ID 对齐工作线程，再用每份快照内部的锁标识还原边。本题的 `LeftMonitor` 与 `RightMonitor` 类型可以对应 MXBean 的身份哈希和 jcmd 快照里的对象地址。[复位重跑](results/executor-01/after-reset.txt) · [ThreadMXBean](https://docs.oracle.com/en/java/javase/21/docs/api/java.management/java/lang/management/ThreadMXBean.html) · [JDK 21 jcmd](https://docs.oracle.com/en/java/javase/21/docs/specs/man/jcmd.html)

实测覆盖 JDK 21 的平台线程和这两个对象监视器。统一锁顺序的结论要求这组锁的获取路径都遵守同一顺序。线程转储和检测结果描述采样当时的 JVM，耗时、PID 和对象标识可以随运行变化。

## 面试要点

- **如何在转储里认出死锁？** 用 `waiting to lock` 和 `locked` 连接等待者与持有者，再沿边找环。本题基线可以沿 A → R → B → L → A 走回 A。[等待关系复算](results/executor-01/verification.txt)
- **统一锁顺序起什么作用？** 为同一组锁规定统一顺序，让仍在等 L 的线程无法先持有 R。对照组证明在这两个线程和锁的模型中，放行后双方均完成。[对照日志](results/executor-01/after-reset.txt)
- **看到 `BLOCKED` 能得出什么？** 线程在等待进入监视器。对照组 B 同样为 `BLOCKED`，当时只有 B 等 A 的单向边，闩锁放行后两个任务都完成。[首跑证据](results/executor-01/fresh.txt)

## 独立交接

实施批次为 `executor-01`。从两份原始日志重建等待边的命令和输出见[复算记录](results/executor-01/verification.txt)。[Java 任务计划](../plan.md)
