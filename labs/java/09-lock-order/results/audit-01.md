# Java 09 独立审核

decision PASS

审核员 `java-09-auditor`，2026-12-02。受审分支 `lab/java-09-lock-order`，设计提交 `1430632`，实施提交 `7c05265`。两个提交之间的设计文件一致。独立复跑在 Darwin arm64、Eclipse Temurin `21.0.10+7-LTS` 上执行。启动前核对了工作树、运行时、实验进程及临时目录。[预注册设计](../design.md) · [环境记录](auditor-01/environment.txt)

## 静态审查

- **对照变量**。每组使用新 JVM、相同的 G1 与堆参数、同一份线程名称输入。两个工作线程均由 `Thread.ofPlatform().daemon()` 创建，调用同一双层 `synchronized` 任务，内层只累加完成数。A 始终 L → R，B 由组别选择 R → L 或 L → R。L、R 是两个独立对象，分别使用不同类型，可把两种采样格式中的监视器对应起来。[工作 JVM](../LockOrderLab.java#L24-L32) · [工作线程与任务](../LockOrderLab.java#L59-L112) · [进程控制器](../LockOrderControl.java#L14-L17)
- **采集时序**。A 持有 L 后通知主线程启动 B。相反顺序确认 A、B 各自持有第一把锁且都在同一个闩锁等待，再放行并确认双向等待；一致顺序确认 B 等待 A 的 L，此时采集线程栈，随后才放行并等待两个任务结束。轮询间隔只限制采样频率。阶段确认使用实际线程状态、监视器和拥有者。[工作线程与现场判据](../LockOrderLab.java#L69-L125) · [诊断时序](../LockOrderControl.java#L42-L64)
- **诊断含义**。用 `ThreadMXBean` 的锁身份与拥有者 ID 匹配，和 `jcmd` 同一份转储内部的对象地址匹配，分别重建等待边。线程名和 Java 线程 ID 可用于对齐两份采样；锁地址与身份哈希应按各自的表示读取。Java SE 21 的 `findDeadlockedThreads()` 搜索平台线程之间的循环等待。对照组 B 为 `BLOCKED`，依然只有指向 A 的单边，和 API 定义一致。[ThreadMXBean](https://docs.oracle.com/en/java/javase/21/docs/api/java.management/java/lang/management/ThreadMXBean.html#findDeadlockedThreads()) · [JDK 21 jcmd](https://docs.oracle.com/en/java/javase/21/docs/specs/man/jcmd.html) · [JLS 21 同步语义](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.1) · [实验说明](../README.md)
- **入口和回收**。五步入口可直接按说明运行，`up` 编译时启用 `-Xlint:all -Werror`，并用同套 JDK 运行 `jcmd <pid> VM.version`。控制器等待握手、诊断和子进程退出均设有时限，`finally` 负责回收。两轮实际触发基线的受控终止，强制杀进程回退仅检查了代码。[运行入口](../run.sh) · [超时与回收](../LockOrderControl.java#L82-L128) · [首跑](auditor-01/fresh.txt) · [复位重跑](auditor-01/after-reset.txt)

## 独立复跑

按 `up → seed → run → reset → seed → run → down` 执行。复位后查到种子已删除且编译结果仍在，此时额外执行一次 `run`，实际退出码为 2。重新播种后种子及主类文件的 SHA-256 与首跑一致。日志合并标准输出与错误输出，并去除行末空白。[首跑](auditor-01/fresh.txt) · [复位重跑](auditor-01/after-reset.txt)

| 组别与阶段 | 两轮独立复跑结果 |
| --- | --- |
| 相反顺序，放行前 | A 持 L，B 持 R，二者在同一个闩锁等待。监视器等待图无边，MXBean 返回 `null`，完成数为 0。 |
| 相反顺序，放行后 | A 等待 B 持有的 R，B 等待 A 持有的 L。MXBean 返回工作线程 ID `[20, 21]`，两份 jcmd 栈均能还原 A → R → B → L → A，并报告 1 个 Java 层死锁。完成数为 0，控制器在采集后终止实验 JVM。 |
| 一致顺序，放行前 | MXBean 与 jcmd 均还原 B → L → A。A 持有 L 并等待闩锁，B 等待进入 L 且未持有 R。MXBean 返回 `null`，完成数为 0。 |
| 一致顺序，放行后 | A、B 均 `TERMINATED`，两个 `join` 返回成功，完成数为 2，实验 JVM 正常退出。 |

独立脚本逐组校验了实际诊断命令、快照与放行次序，并从完整工作线程栈重建监视器等待边。独立审核与实施批次各两轮，四轮的等待关系和完成结果一致。审核的四个分组 JVM PID 为 `61286`、`61288`、`61302`、`61304`。两批各有 13 个 PID，互不重叠。[复算脚本](auditor-01/reconstruct.py) · [四轮复算输出](auditor-01/verification.txt)

运行期间采样了本题工作目录、宿主机临时目录及用户临时目录中的附加诊断路径，实际观察到五个被诊断 JVM 的附加套接字。执行 `down` 后，逐 PID 检查三个控制器、五个实验或探针 JVM、五个 jcmd，确认相应进程、`.java_pid<PID>`、`.attach_pid<PID>` 和 `.lab-data` 均已清理。两轮用原生 JVM 和本地管道及附加套接字执行。[清理原始记录](auditor-01/cleanup.txt)

实验结论适用于本版本平台线程及这两把对象监视器。实际工作线程中，统一顺序避免了本题中的循环等待。死锁判定来自锁的持有和等待关系，线程状态用于定位待检查的线程。

## 实际检查

| 命令 | 结果 |
| --- | --- |
| `./run.sh up`、`seed`、`run`、`reset`、复位后二次 `seed` 和 `run`、`down` | 全部退出 0，诊断进程正常退出，所需原始证据及清理记录齐全。 |
| `./run.sh run`（复位后未播种时） | 退出 2，提示先运行 `seed`。 |
| `python3 results/auditor-01/reconstruct.py` | 退出 0，新输出与归档逐行一致。 |
| `git diff --exit-code 1430632 HEAD -- labs/java/09-lock-order/design.md` | 退出 0，受审实现沿用原设计。 |
| `sh -n labs/java/09-lock-order/run.sh` | 退出 0。 |
| `python3 scripts/lab.py --base 7c05265` | 退出 0，Java 09 显示 `AUDITED`，既有事件和证据检查通过。 |
| `git diff --check` | 退出 0。 |
