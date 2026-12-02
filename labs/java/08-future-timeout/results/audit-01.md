# Java 08 独立审核

decision PASS

审核员 `java-08-auditor`，2026-12-02。受审分支 `lab/java-08-future-timeout`，设计提交 `1e8a516`，实施提交 `6c76c51`。设计文件在两提交间一致。审核从干净的方向工作树开始。 [预注册设计](../design.md) · [审核环境](auditor-01/environment.txt) · [复核输出](auditor-01/verification.txt)

## 静态审查

- **变量控制与入口。** 两组各启动独立的 Temurin JVM，固定堆参数、G1、合成输入、单平台工作线程和容量 1 的队列。两组共用一个限时 `get(2, SECONDS)` 路径。对照组在 A 已启动且 B 已入队之后才设置 `orTimeout(200, MILLISECONDS)`，并用对象身份断言其返回原 Future。五步入口可直接执行。启动探针检查实际 JVM 版本，编译和 JVM 各有进程级超时，Java 内的启动等待、任务退出和执行器关闭也都有上界。 [五步入口](../run.sh#L14) · [分组与观察](../FutureTimeoutLab.java#L54)
- **任务占用与排队证据。** A 在启动闩锁放开前写入线程引用和运行状态。主线程确认启动后用 `execute(b)` 提交 B，入队及放行前均对真实队列执行 `contains(b)`，并核查队列长度、B 的启动闩锁和 A 的运行状态。测试在放行后等待 B 的 `get` 成功，按 `Thread` 对象身份确认复用同一个 worker。A 的任务体单独记录 `RETURNED` 或中断等退出状态，日志中的 `Future.State` 与任务体状态各有独立来源。 [队列断言](../FutureTimeoutLab.java#L123) · [对象身份核对](../FutureTimeoutLab.java#L81) · [任务 A](../FutureTimeoutLab.java#L165) · [Java 21 CountDownLatch](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/CountDownLatch.html)
- **原理与边界。** 基线的直接 `TimeoutException` 对应本次等待到期，A 的 Future 仍可接收其正常结果。对照的 `ExecutionException` 包含 Future 保存的 `TimeoutException`。A 从任务体正常返回后，最终 Future 仍保持异常状态。实测限定于该版本、已经进入的 A、主动释放闩锁的任务体和单线程执行器。两条日志的单调时间差受调度和日志开销影响，只用于描述本次观察。主动取消和外部 I/O 的资源回收需独立验证。 [调用方异常分支](../FutureTimeoutLab.java#L105) · [实验原理](../README.md#原理分析) · [Java 21 Future.get](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/Future.html#get(long,java.util.concurrent.TimeUnit)) · [Java 21 CompletableFuture.orTimeout](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/CompletableFuture.html#orTimeout(long,java.util.concurrent.TimeUnit))

## 独立复跑

Darwin arm64、Eclipse Temurin `21.0.10+7-LTS`。本题使用本地 JVM，无容器、监听端口或外部依赖。首跑前 `.lab-data` 不存在，实验类进程扫描为空。复位后输入文件消失，三个 class 文件哈希各自保持一致，重新播种与首跑输入逐字节相同。 [环境](auditor-01/environment.txt) · [首跑](auditor-01/fresh.txt) · [复位重跑](auditor-01/after-reset.txt)

| 轮次 | 分组 | PID | `get` 观察耗时 | 调用方异常 | A Future 观察点 → 最终 |
| --- | --- | ---: | ---: | --- | --- |
| 首跑 | 基线 | 55198 | 2010.715 ms | `TimeoutException` | `RUNNING` → `SUCCESS` |
| 首跑 | 对照 | 55201 | 210.369 ms | `ExecutionException`，原因为 `TimeoutException` | `FAILED` → `FAILED` |
| 复位重跑 | 基线 | 55214 | 2010.813 ms | `TimeoutException` | `RUNNING` → `SUCCESS` |
| 复位重跑 | 对照 | 55220 | 210.541 ms | `ExecutionException`，原因为 `TimeoutException` | `FAILED` → `FAILED` |

四组的 `B_QUEUED` 和 `BEFORE_RELEASE` 快照均显示 B 确实待在队列中且未开始，A 的任务体为 `RUNNING`，工作线程为 `TIMED_WAITING`，`a_interrupted=false`。四组均按 `GET_END` → `BEFORE_RELEASE` → `RELEASE_A` → `A_EXIT` → `B_START` → `B_COMPLETE` 记录。A 均正常返回且未收到中断，B 均在同一个线程完成。同版实施批次与审核批次的八个分组在异常类型、状态、队列和退出顺序上均一致。八个分组和两个版本探针共计十个不同 JVM PID。 [实施首跑](executor-01/fresh.txt) · [实施复位](executor-01/after-reset.txt) · [跨批次复核](auditor-01/verification.txt)

审核四组均记录执行器终止、工作线程已 join 且未存活。执行 `down` 后，`.lab-data` 已移除，探针 `55190` 与四个实验 PID 逐一查询均无进程，实验类进程扫描为空。 [清理输出](auditor-01/cleanup.txt)

## 实际检查

| 命令 | 结果 |
| --- | --- |
| `git diff --exit-code 1e8a516 6c76c51 -- labs/java/08-future-timeout/design.md` 和 `sh -n labs/java/08-future-timeout/run.sh` | 均退出 0，设计一致、脚本语法通过。 |
| 实验目录下 `./run.sh up` → `seed` → `run` → `reset` → `seed` → `run` → `down` | 七步均退出 0，空环境启动、复位及清理核查通过。 |
| `python3 -` 解析原始日志 | 退出 0，核验八个分组的阶段顺序、关键状态、耗时和十个 PID。 |
| `python3 scripts/lab.py --base 6c76c51`、`python3 scripts/lab.py`、`git diff --check`、`git diff --cached --check` | 均退出 0，Java 08 派生为 `AUDITED`。 |
