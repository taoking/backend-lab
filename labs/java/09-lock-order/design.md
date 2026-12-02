# Java 09 · 锁顺序与死锁诊断

用户确认本题使用平台线程及对象监视器，对照相反和一致的加锁顺序。设计者 `java-09-owner`。

## 实验问题与对照

线程无法推进时，怎样区分正常锁等待和循环等待？固定两个对象监视器 L、R 与两个平台线程。线程 A 始终按 L → R 加锁。基线线程 B 按 R → L，对照线程 B 按 L → R。唯一自变量是 B 的取锁顺序。固定 Temurin `21.0.10+7-LTS`、JVM 配置和任务体。每组新 JVM，无监听端口、容器和第三方库。

用同一控制协议建立可验证现场。A 持有 L 后启动 B，A 在统一放行点等待。在相反顺序中，确认 B 持有 R 后再同时放行二者请求第二把锁。在一致顺序中，先记录 B 已等待 A 持有的 L，再进行同样的放行。B 取得第一把锁后经过同一放行点。按锁持有/等待证据决定采集时机，避免用固定睡眠猜测线程状态。记录线程 ID、锁标识、拥有者、调用栈以及实际的检测命令与 JVM 标识。仅在本题进程内制造等待。用有上界的父进程收集机制确保两组均能退出并清理。

## 预期与复跑判据

- 相反顺序中，`ThreadMXBean.findDeadlockedThreads()` 应返回两个参与者，线程转储能按两个锁的标识还原双向等待边。使用该 JDK 的 `jcmd <pid> Thread.print -l` 或等价的 JDK 线程转储工具现场取证。
- 一致顺序中，至少捕捉到 B 等待 A 的单向锁边，检测器无循环，放行后两条线程均完成。仅凭线程状态 `BLOCKED` 不能判断死锁。比较线程与锁之间的边和终止状态；PID、对象标识、采样时延允许变化。
- 按五步入口交付。实施者与独立审核员各自从空环境和复位环境取得线程转储与结构化检测输出。保留命令、原始线程现场、等待关系复算及实验 JVM/临时目录零残留。诊断范围限本版本平台线程和对象监视器。

[ThreadMXBean.findDeadlockedThreads](https://docs.oracle.com/en/java/javase/21/docs/api/java.management/java/lang/management/ThreadMXBean.html#findDeadlockedThreads()) · [JDK 21 jcmd](https://docs.oracle.com/en/java/javase/21/docs/specs/man/jcmd.html)
