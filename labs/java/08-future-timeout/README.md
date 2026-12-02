# Java 08 · 异步超时与工作线程占用

调用方在等待 `CompletableFuture` 时超时，唯一的工作线程什么时候能接手下一项任务？[预注册设计](design.md)

## 环境配置

实测使用 Darwin arm64、Eclipse Temurin `21.0.10+7-LTS` 和本机 `timeout` 命令。五步入口从 `JAVA_HOME/bin` 或 `PATH` 使用 `java` 和 `javac`。两组固定 `-Xms128m -Xmx128m -XX:+UseG1GC`，任务只用 JDK，无容器、外部库或监听端口。入口用 `timeout -k 2s 30s` 限定单个编译或 JVM 进程，工作线程和执行器另有代码内的等待上界。[运行环境](results/executor-01/environment.txt)

## 测试代码

[FutureTimeoutLab.java](FutureTimeoutLab.java) 在各组的独立 JVM 中创建一个平台工作线程和容量为 1 的队列。种子固定 A、B 的输入标识。

1. 用该执行器启动 A 的 `supplyAsync`。主线程先等待启动闩锁，A 留在放行闩锁上。
2. 用 `execute` 直接提交 B 的 `FutureTask`。查找队列中的 B 对象，并检查 B 的启动闩锁和 A 的独立运行状态。
3. 对照组在此时对 A 的 Future 调用 `orTimeout(200, MILLISECONDS)`。两组接着都用 `get(2, SECONDS)`，记录异常类型、Future 状态和队列快照。
4. 放行 A，记录 A 退出及中断状态，等待 B 完成，核对两个任务用的是同一个 `Thread` 对象，并读取 A 的 Future 最终结果。日志用 `System.nanoTime()` 记录组内经过时间。

## 运行命令

在本实验目录执行。macOS 可用 `/usr/libexec/java_home -v 21` 查找并设置 `JAVA_HOME`。

```sh
./run.sh up      # 编译并通过实际 JVM 探针验证版本
./run.sh seed    # 写入两条固定任务输入
./run.sh run     # 依次执行基线组和对照组
./run.sh reset   # 移除输入文件，保留编译结果及归档
./run.sh seed
./run.sh run
./run.sh down    # 移除 .lab-data
```

## 预期现象

基线组的调用方应直接收到 `TimeoutException`，A 的 Future 在观察点仍待完成。对照组应收到 `ExecutionException`，原因为 `TimeoutException`，A 的 Future 已异常完成。两组在该观察点都应看到 B 排队、A 仍占用工作线程。放行后应看到 A 未收到中断并正常退出，随后 B 在同一线程启动并完成。

## 真实运行结果

`java-08-executor` 于 2026-12-02 从空环境首跑并复位重跑。表中耗时按 `GET_START` 到 `GET_END` 的单调时间戳之差计算。

| 分组 | `get` 耗时（首跑 / 复跑） | `get` 抛出的异常 | A Future（观察点 → 最终） |
| --- | ---: | --- | --- |
| 基线 | 2011.4 / 2011.0 ms | `TimeoutException` | `RUNNING` → `SUCCESS`，结果为 `request-A-001` |
| 对照 | 211.2 / 210.9 ms | `ExecutionException`，原因为 `TimeoutException` | `FAILED` → `FAILED`，保留同一个异常类型 |

四组在 `BEFORE_RELEASE` 均记录 `b_queued=true`、`b_started=false`、`a_state=RUNNING`、`thread_state=TIMED_WAITING`、`a_interrupted=false`。随后均按 `RELEASE_A` → `A_EXIT` → `B_START` → `B_COMPLETE` 的顺序发生。A 退出均为 `RETURNED`、`interrupted=false`，B 完成均为 `SUCCESS`、`same_worker=true`。[首跑](results/executor-01/fresh.txt) · [复位重跑](results/executor-01/after-reset.txt)

复位删除了种子文件，主类字节码的 SHA-256 值保持一致。四个实验 JVM 都报告执行器已终止、工作线程已退出。执行 `down` 后，探针及四个实验 JVM 的 PID 均查无进程，`.lab-data` 已移除。[清理记录](results/executor-01/cleanup.txt)

## 原理分析

`get(timeout, unit)` 的超时限制本次调用的等待时间。基线组调用返回后，Future 仍可由 A 的正常结果完成。`orTimeout` 则在到期时尝试异常完成同一个 Future，故对照组的 `get` 读取到保存的异常，A 后来正常返回也无法覆盖这个结果。[Future.get](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/Future.html#get(long,java.util.concurrent.TimeUnit)) · [CompletableFuture.orTimeout](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/CompletableFuture.html#orTimeout(long,java.util.concurrent.TimeUnit)) · [首跑](results/executor-01/fresh.txt)

对照组在 Future 异常完成后仍能观察到唯一的工作线程停在 A 的放行闩锁上。B 的队列对象和启动闩锁提供了后续任务尚未获得线程的证据。A 从任务体返回后，同一线程才开始执行 B。实验由调用方主动放行 A，实测时间描述此次调度。底层操作的主动取消以及其他类型的阻塞行为需要另设对照。[复位重跑](results/executor-01/after-reset.txt)

## 面试要点

- **200 毫秒超时会释放工作线程吗？** 这个单线程执行器中，`orTimeout` 先异常完成 A 的 Future。A 仍等待放行，此时 B 还在队列里。[对照日志](results/executor-01/fresh.txt)
- **如何区分两种超时？** `get` 直接抛 `TimeoutException` 表示这次等待到期。包着 `TimeoutException` 的 `ExecutionException` 表示读取到了 Future 的异常结果。[两组日志](results/executor-01/fresh.txt)
- **容易说错的地方是什么？** 用 `Future.isDone()` 推断任务已退出。对照组的 `done=true` 出现在 A 的正常退出和 B 开始之前。[时序日志](results/executor-01/after-reset.txt)

## 独立交接

实施批次为 `executor-01`，原始运行和清理输出已归档，复跑时可基于相同种子和事件顺序比对，耗时允许随调度变化。[Java 任务计划](../plan.md)
