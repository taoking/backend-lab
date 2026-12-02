# Java 07 · 线程池复用与请求上下文

用户确认本题比较复用工作线程时是否在 `finally` 清理请求上下文。设计者 `java-07-owner`。

## 实验问题与对照

请求 A 在异常结束时留下的 `ThreadLocal` 值，后续请求 B 在复用同一线程时能否读到？基线请求 A 省略 `remove()`，对照请求 A 在 `finally` 调用 `remove()`。固定 Temurin `21.0.10+7-LTS`、JVM 参数、单工作线程执行器、两个任务的输入及顺序。每组用新 JVM 或独立新建的执行器。使用合成请求标识，不需要外部库、端口和容器。

A 和 B 均用 `submit` 提交。A 记录线程 ID，设置固定上下文，随后抛出预设异常。主线程以有限等待验证 A 的 Future 确实异常完成，再提交 B。B 在设置任何上下文之前记录线程 ID 和第一次 `get()` 的值。用同一方案结束执行器，清理并等待工作线程退出。

## 预期与复跑判据

- 每组必须核实 A 和 B 由同一个工作线程执行、A 的异常类型和消息一致、B 已真实执行。预期基线 B 读到 A 的请求标识，对照 B 读到默认 `null`。不同结果保留原始证据并检查线程是否被替换、上下文的读写点和任务包装。
- 实施者和审核员各完成空环境首跑与复位重跑，留存两组任务的顺序、线程 ID、Future 状态、B 的实际读取值及清理结果。报告区分一次线程复用造成的上下文残留与长期堆保留。教学文档说明异常路径为何应在使用上下文的工作线程内清理。

[ThreadLocal.remove](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/ThreadLocal.html#remove()) · [ExecutorService.submit](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/ExecutorService.html#submit(java.util.concurrent.Callable))
