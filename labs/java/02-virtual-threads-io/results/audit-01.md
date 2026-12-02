# Java 02 独立审核

审核员 `java-02-auditor`，审核日期 `2026-12-02`（UTC+08:00），受审提交 `02c3853cf5264dbbf394076e4d628f5f0be88a7c`。

decision PASS

## 静态审查

| 检查项 | 核对依据 |
| --- | --- |
| TCP 对照变量 | 同档只替换平台与虚拟线程工厂。每个请求启动一个线程，提交、栅栏、TCP 地址、请求和回包校验、超时、重置与采样路径实际共用。四臂各用新 JVM，顺序为 16 平台、16 虚拟、128 虚拟、128 平台。[预注册设计](../design.md) · [运行入口](../run.sh#L87) · [客户端](../VirtualThreadIo.java#L188) |
| 预热与下游约束 | 下游监听环回地址，32 个平台线程和 256 个排队位置。每个请求睡眠 100 ms 后返回固定字节。每臂做一波同档预热，归零下游计数后记录四波正式样本。客户端核对服务端接纳、完成、错误和活跃峰值，测完每波才启动下一波。[下游](../VirtualThreadIo.java#L54) · [客户端](../VirtualThreadIo.java#L188) |
| 延迟与线程采样 | 每请求时延从开始连接到校验响应，nearest-rank P99 基于各正式波的成功样本。吞吐分母为四波放行至任务结束的时间总和。空闲基线在预热后采，峰值取在途样本最大值。Darwin `ps -M -o pid= -p PID` 按目标 PID 后缀计数，进程总线程数包括 JVM 内部和采样线程。实际采样间隔包含 `ps` 运行耗时，峰值为离散估计。[每波实现](../VirtualThreadIo.java#L237) · [采样实现](../VirtualThreadIo.java#L292) |
| Pinning 对照与 JFR | 两组都使用 8 个虚拟线程和 150 ms 睡眠，唯一变化是在睡眠期间持有每任务私有 monitor。事件启用 20 ms 阈值及堆栈。审核从二进制用独立 `jfr print` 提取，并用任务方法和睡眠堆栈匹配实验事件。[探针](../PinningProbe.java#L21) · [Java 21 虚拟线程](https://docs.oracle.com/en/java/javase/21/core/virtual-threads.html) · [JDK 21 jfr](https://docs.oracle.com/en/java/javase/21/docs/specs/man/jfr.html) |
| 启动、复位与清理 | `up` 通过同一 TCP 请求验证服务就绪，`reset` 清零计数并移除种子与录制。关闭服务前校验 PID 的命令行归属，随后移除本题临时目录。[运行入口](../run.sh#L19) |

## 干净环境复跑

在同一实验工作树中运行原生 Eclipse Temurin `21.0.10+7-LTS`、Darwin arm64。首跑前确认 `.lab-data`、实验 JVM、13520 TCP 监听，以及 `lab-java` 容器、网络、卷均为空。独立下游 JVM PID 为 `95386`，启动时间为 `1796178733614` ms。核对实施与审核的四轮共 30 个 PID 和 JVM 启动时间组合均各异。两轮实验各完成 `up → seed → run` 或 `reset → seed → run`，合计 8 个客户端臂，结束时完成 `down`。[环境](auditor-01/environment.txt) · [独立首跑](auditor-01/fresh.txt) · [独立复位重跑](auditor-01/after-reset.txt) · [清理](auditor-01/cleanup.txt)

对两轮实施和两轮审核日志复算，覆盖 16 个客户端臂、64 个正式波及 4,608 个成功请求，结果与原日志逐项一致。两档每臂每轮分别成功 64、512 个。下游接纳和完成等于客户端成功数，错误均为 0，两个并发档的活跃峰值分别为 16、32。按臂验证每个 OS 样本的 PID 和相对采样时间。对空闲下游补测时，同一个 JVM 的 `ps` 数据行和 `top` 线程数均为 53。补测前的辅助检查把 `ps` 标题行计入总行数，正式采样代码按 PID 后缀过滤，原始样本留档。[全量复算](auditor-01/verification.txt) · [原始 ps 输出](auditor-01/darwin-ps.txt) · [ps 和 top 交叉检查](auditor-01/darwin-ps-crosscheck.txt)

| 并发 | 每请求线程 | 客户端 OS 线程峰值样本 | 四轮吞吐（请求/秒） | 四轮 P99（ms） |
| ---: | --- | ---: | ---: | ---: |
| 16 | 平台 | 42 | 143.769–144.131 | 110.881–112.239 |
| 16 | 虚拟 | 32 | 143.166–143.856 | 111.006–112.002 |
| 128 | 平台 | 154 | 292.538–295.313 | 427.261–432.463 |
| 128 | 虚拟 | 33 | 290.159–294.877 | 426.723–431.845 |

在并发 128 时，两种模式都达到下游 32 个工作线程的上限。四轮的虚拟线程组相对平台组吞吐变化为 −0.813% 至 +0.052%，P99 变化为 −1.201% 至 +0.656%。底层线程占用的差异稳定，两个性能指标的实测范围有重叠。约 0.43 秒的长尾与容量 32 的下游分批处理 128 个等待 100 ms 的请求相符。结论限于固定下游、指定 JDK 和合成回环负载，16 档每臂样本 64 个，其 nearest-rank P99 等于该臂样本最大值。[复算与配对](auditor-01/verification.txt)

两轮独立探针的每组均有 8 个任务正常完成。独立 `jfr print` 的基线事件数均为 0，monitor 组均为 8，各 worker 一条，堆栈包含 `parkOnCarrierThread`、`Thread.sleep` 和 `PinningProbe` 的持锁睡眠行。独立两轮基线耗时约 161 ms，monitor 组约 320–321 ms，与 4 条载体分两批运行相符。此处验证的是 Temurin JDK 21.0.10 下的现象。[首轮基线](auditor-01/fresh-jfr-baseline.txt) · [首轮 monitor](auditor-01/fresh-jfr-monitor.txt) · [复位基线](auditor-01/after-reset-jfr-baseline.txt) · [复位 monitor](auditor-01/after-reset-jfr-monitor.txt)

## 检查命令

| 命令 | 结果 |
| --- | --- |
| `sh -n ./run.sh` | 通过。 |
| `./run.sh up`、`./run.sh seed`、`./run.sh run`、`./run.sh reset`、`./run.sh seed`、`./run.sh run`、`./run.sh down` | 均退出 0。启动严格编译成功，复位后数据有效，清理通过。 |
| `jfr print --events jdk.VirtualThreadPinned --stack-depth 16 <recording>` | 四份录制 CLI 提取均退出 0，堆栈和实验事件计数与程序文本一致。 |
| `/bin/ps -M -o pid= -p PID`、`/usr/bin/top -l 1 -n 1 -pid PID -stats pid,th` | 补测中 53 条目标 PID 数据行对应 53 个线程，辅助检查中的表头问题已纠正。 |
| `python3 -`（审核复算） | 四轮确定性指标和各臂性能汇总复算一致。 |
| `python3 -B -m unittest discover -s scripts -v` | 10 项通过。 |
| `python3 scripts/lab.py --base 02c3853` | 校验通过，本题状态为 `AUDITED`。 |
| `git diff --check`、`git diff --cached --check` | 通过。 |
