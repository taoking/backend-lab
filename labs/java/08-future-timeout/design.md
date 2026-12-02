# Java 08 · 异步超时与工作线程占用

用户确认本题观察 `CompletableFuture.orTimeout()` 后底层任务与工作线程何时释放。设计者 `java-08-owner`。

## 实验问题与对照

固定一个单工作线程执行器。任务 A 确认进入后在闩锁上等待，随后提交任务 B，确认 B 处于等待队列。基线不设置 Future 超时，对照对已进入运行的 A 调用 `orTimeout(200, MILLISECONDS)`。两组使用同一带上界的调用方观察，例如 `get(2, SECONDS)`，并在记录任务状态后才释放 A 的闩锁。所有等待、进程和执行器关闭都有上界。固定 Temurin `21.0.10+7-LTS`、同一组 JVM 参数、输入、线程池、任务开始和闩锁顺序，各组从新 JVM 或新执行器开始。无需容器、监听端口和外部库。

## 预期与复跑判据

- 基线观察点预期只发生调用方 `get` 等待超时，A 的 CompletableFuture 仍未完成。对照预期 `get` 收到以 `TimeoutException` 为原因的 `ExecutionException`，A 的 CompletableFuture 已异常完成，底层 A 仍持有工作线程，且 B 仍未开始。两组都在放行后观察 A 正常退出、B 启动及完成。检查底层 A 是否被中断，并区分 Future 的最终结果与底层任务的独立退出记录。
- 用单调时间和明确的事件顺序解释调用方超时、底层工作退出与工作线程空闲。精确毫秒数允许漂移，顺序、异常类型、任务处于排队/运行/退出的证据须严格核对；不要用延时作为任务已进入的唯一证明。
- 使用五步入口，实施者和审核员分别从干净环境首跑并在复位后重跑，记录实际环境、原始事件与进程退出和临时目录清理。

[CompletableFuture.orTimeout](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/CompletableFuture.html#orTimeout(long,java.util.concurrent.TimeUnit))
