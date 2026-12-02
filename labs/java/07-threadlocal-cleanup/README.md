# Java 07 · 线程池复用与请求上下文

请求 A 异常结束后，如果请求 B 复用同一工作线程，B 能否读到 A 的 `ThreadLocal` 值？[预注册设计](design.md)

## 环境配置

实测环境为 Darwin arm64 和 Eclipse Temurin `21.0.10+7-LTS`。五步入口从 `JAVA_HOME/bin` 或 `PATH` 使用 `java`、`javac`。两组 JVM 均为 `-Xms128m -Xmx128m -XX:+UseG1GC`。实验只依赖 JDK，运行所需端口和容器数量均为 0。[环境输出](results/executor-02/environment.txt)

## 测试代码

[ThreadLocalCleanupLab.java](ThreadLocalCleanupLab.java) 为每组在独立 JVM 中创建单平台线程执行器。`seed` 写入固定的合成请求标识 `request-A-001`。基线组和对照组的唯一区别是 A 的 `finally` 是否调用 `remove()`。

1. 通过 `submit` 提交 A。A 记录工作线程、设置上下文，然后抛出 `IllegalStateException("request-a-failed")`。
2. 主线程用 `Future.get(5, SECONDS)` 等待 A，核对 Future 状态、异常实际类型和消息，再 `submit` B。
3. B 记录工作线程和第一次 `get()` 的实际值，读完后清理上下文。主线程验证 B 成功和两项任务使用了同一 `Thread` 对象。
4. 两组都关闭执行器，等待执行器终止，再限时 `join` 参与实验的线程。

## 运行命令

在本实验目录执行。macOS 可先通过 `/usr/libexec/java_home -v 21` 查找并设置 `JAVA_HOME`。

```sh
./run.sh up      # 编译并实际启动 JVM 探针，校验运行时版本
./run.sh seed    # 写入固定请求标识
./run.sh run     # 依次运行两组
./run.sh reset   # 删除标识文件，保留 class 和已归档证据
./run.sh seed
./run.sh run
./run.sh down    # 删除 .lab-data
```

## 预期现象

两组中 A 的 Future 均应因同一预设异常而失败，B 应成功且复用 A 的工作线程。基线组 B 应读到 `request-A-001`，对照组 B 应读到默认 `null`。程序打印实际值、PID 和工作线程 ID 后判定是否满足预期。

## 真实运行结果

`java-07-executor` 于 2026-12-02 完成正式批次 `executor-02`。四个 JVM 中 A 的 Future 均为 `FAILED`，异常均为 `IllegalStateException: request-a-failed`，B 的 Future 均为 `SUCCESS`。A 与 B 的线程 ID 只在各自 PID 内比较，程序另核实了对象身份。

| 轮次 | 分组 | JVM PID | A、B 线程 ID | B 首次读取 |
| --- | --- | ---: | --- | --- |
| [首跑](results/executor-02/fresh.txt) | 基线 | 48444 | 20、20 | `request-A-001` |
| 首跑 | 对照 | 48445 | 20、20 | `null` |
| [复位重跑](results/executor-02/after-reset.txt) | 基线 | 48455 | 20、20 | `request-A-001` |
| 复位重跑 | 对照 | 48456 | 20、20 | `null` |

`reset` 删除了标识文件，前后的 class SHA-256 一致。四组执行结束时都记录了 `terminated=true`、`joined=true`、`alive=false`。`down` 后 `.lab-data` 已移除，探针和四组 JVM 的 PID 均查无进程。[清理核验](results/executor-02/cleanup.txt)

## 原理分析

`ThreadLocal` 的读写和删除以当前线程为作用域。A 的任务结束后，同一工作线程中留存的值仍能被 B 读到。对照组在工作线程的 `finally` 中删除该值，于是 B 的下一次 `get()` 使用 `initialValue()`，普通 `new ThreadLocal<>()` 的默认值为 `null`。[ThreadLocal API](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/ThreadLocal.html)

这里用 `submit` 提交 A，任务异常由 Future 记录，`get()` 把它作为 `ExecutionException` 的原因交给主线程。主线程确认异常后提交 B，原始日志同时证明了任务先后与工作线程复用。[Future API](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/Future.html) · [首跑阶段日志](results/executor-02/fresh.txt)

实测证据覆盖同一工作线程连续执行两项请求时的上下文残留。长期堆保留需要在长寿命工作线程和持续任务下另测对象可达性与存活量。

## 面试要点

- **请求失败后为什么会串上下文？** 工作线程继续接任务，线程上的 `ThreadLocal` 值仍在，后续任务用同一个 `ThreadLocal` 即可读到。[基线日志](results/executor-02/fresh.txt)
- **应该在哪里清理？** 在设置上下文的工作线程上用 `try/finally` 包住业务逻辑，退出前调用 `remove()`，覆盖正常与异常路径。主线程调用 `remove()` 只影响主线程自己的值。[对照日志](results/executor-02/after-reset.txt) · [ThreadLocal.remove](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/ThreadLocal.html#remove())
- **容易说错的地方是什么？** `Future` 的失败状态描述任务结果。判断工作线程是否退出或被复用，需要另看线程身份与退出证据。[任务和线程阶段日志](results/executor-02/fresh.txt)

## 独立交接

首批的 macOS PID 提取命令漏掉了逐个探测，原始输出已归档。修正取证命令后完整重跑，实施事件和证据入口见方向计划。[首批诊断](results/executor-01/diagnosis.md) · [Java 任务计划](../plan.md)
