# Java 01 独立审核

审核员 `java-01-auditor`，审核日期 `2026-12-02`（UTC+08:00），受审提交 `7a73391283234958c165327e067b7eb2985c798b`。

decision PASS

## 静态审查

| 检查项 | 复核依据 |
| --- | --- |
| 选题与控制变量 | `runArm(6, tasks)` 与 `runArm(2, tasks)` 使用同一份输入并顺序运行，每臂新建线程池。核心线程 2、最大线程 4、`ArrayBlockingQueue`、`AbortPolicy`、30 秒保活、默认核心线程不超时、JVM 参数均固定。[预注册设计](../design.md) · [Java 实现](../ThreadPoolSaturationLab.java#L33) |
| 逐次快照与末端统计 | 每次 `execute()` 后读取池大小与队列长度，并记录接纳或异常拒绝。任务进入时登记编号并发出信号，采样时按实取的池大小等待入口信号。闩锁保证此前任务无法完成。放行并终止后检查启动、完成与接纳的编号集合相同。[Java 实现](../ThreadPoolSaturationLab.java#L58) |
| 运行入口与异常收尾 | `up` 严格编译后调用同一入口的就绪探针，`reset` 只清输入，`down` 删除本题 `.lab-data/`。任务入口等待与线程池终止等待各有 5 秒上限，`finally` 放行并关闭线程池，仍未终止时调用 `shutdownNow()`。[五步入口](../run.sh) · [关闭路径](../ThreadPoolSaturationLab.java#L83) |
| 原理与局限 | 结合本机 JDK 源码 `ThreadPoolExecutor.execute()`、`runWorker()`，核对核心线程、入队、扩容、拒绝的分支，以及新增线程直接运行首个任务的路径。容量 2 组任务 5、6 先于仍在队列中的 3、4 启动。结论限于锁定版本、固定拒绝策略与一次占住工作线程的突发负载。[Java 21 API](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/ThreadPoolExecutor.html) · [实验说明](../README.md#原理分析) · [独立首跑](auditor-01/fresh.txt) |

## 干净环境独立复跑

在同一实验工作树上以原生 Eclipse Temurin `21.0.10+7-LTS`、Darwin arm64 起新 JVM。首跑前确认 `.lab-data` 不存在，无实验 JVM，`lab-java` 无 Docker 容器、网络和卷，方向保留端口段 `13500–13599` 无 TCP 监听。按 `up → seed → run → reset → seed → run → down` 实测，全部返回 `0`。复位后输入文件已清除，原编译产物仍在。[环境](auditor-01/environment.txt) · [独立首跑](auditor-01/fresh.txt) · [独立复位重跑](auditor-01/after-reset.txt)

| 队列容量 | 放行前已启动任务 | 排队 | 拒绝任务 | 放行后完成任务 |
| --- | --- | ---: | --- | --- |
| 6 | `1、2` | 6 | 无 | `1–8` |
| 2 | `1、2、5、6` | 2 | `7、8` | `1–6` |

两组每轮放行前均完成 0 个，放行后线程池均已终止。用 `python3` 检查四轮的运行参数和每轮 23 条确定性记录，覆盖输入、池配置、16 次提交及两组放行前后快照。四轮逐行一致，符合设计的两组独立判据。各轮实际任务编号用于集合比较，工作线程的启动与完成先后可随调度变化。[四轮复算](auditor-01/verification.txt) · [作者首跑](executor-01/fresh.txt) · [作者复位重跑](executor-01/after-reset.txt)

| 运行轮次 | JVM PID | JVM 启动时间（毫秒） |
| --- | ---: | ---: |
| 作者首跑 | 86168 | 1796174647846 |
| 作者复位重跑 | 86177 | 1796174647913 |
| 独立首跑 | 87159 | 1796174941426 |
| 独立复位重跑 | 87168 | 1796174941493 |

正式复跑结束后，用 `test`、`ps -p`、`jps -l`、`lsof` 及项目标签复核，确认 `.lab-data`、已知 JVM 和项目容器、网络、卷均已清理，保留端口无 TCP 监听。补测 `up` 后直接 `run`，实际因缺少输入以状态 `1` 退出，`down` 后临时目录和两次 JVM 均已清理。[正式清理](auditor-01/cleanup.txt) · [缺输入补测](auditor-01/missing-seed.txt)

## 检查命令

| 命令 | 结果 |
| --- | --- |
| `sh -n ./run.sh` | 退出 `0`，语法检查通过。 |
| `./run.sh up`、`./run.sh seed`、`./run.sh run`、`./run.sh reset`、`./run.sh seed`、`./run.sh run`、`./run.sh down` | 全部退出 `0`，复跑数据逐行一致，资源清理通过。 |
| `python3` 逐行比对两轮作者与两轮审核输出 | 每轮 23 条稳定记录一致，四个 JVM 的 PID 与启动时间组合互异。 |
| `python3 scripts/lab.py --base 7a73391283234958c165327e067b7eb2985c798b` | 退出 `0`，本题登记 `AUDITED`。 |
| `git diff --check`、`git diff --cached --check` | 退出 `0`，补丁检查通过。 |
