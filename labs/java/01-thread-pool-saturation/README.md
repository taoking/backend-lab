# Java 01 · 线程池排队、扩容与拒绝

任务已经开始积压，为什么线程池还没扩到 `maximumPoolSize`？本题让同一批任务持续占住工作线程，逐次观察 `ThreadPoolExecutor.execute()` 如何接纳或拒绝任务。唯一自变量是有界队列容量。[预注册设计](design.md)

## 环境配置

正式结果来自 Darwin arm64 上的 Eclipse Temurin `21.0.10+7-LTS`。`javac` 用 `--release 21` 编译，`java` 用 `-Xms64m -Xmx64m -XX:+UseG1GC` 启动。编译产物与任务文件落在本目录的 `.lab-data/`。`up` 编译后用同一个 JVM 入口跑 `--check` 探针并打印 `entrypoint=ready`。实验直接运行在宿主机上，无监听端口或容器。[环境及版本](results/executor-01/environment.txt) · [探针输出](results/executor-01/fresh.txt)

## 测试代码

[ThreadPoolSaturationLab.java](ThreadPoolSaturationLab.java) 为两个实验臂分别创建新的平台线程池。固定 `corePoolSize=2`、`maximumPoolSize=4`、`keepAliveTime=30s`、`ArrayBlockingQueue` 和 `AbortPolicy`，核心线程不超时。基线用容量 `6`，对照用容量 `2`。

同一提交线程依次用 `execute()` 投递任务 `1` 至 `8`。每个实际启动的任务通过信号量确认进入，再等待同一个 `CountDownLatch` 放行。采样线程在每次提交后读取池大小和队列深度，末端等待实际工作线程数对应的入口信号，再读取已启动、排队、拒绝和完成的数量。释放闩锁后关闭线程池，核对接纳、启动和完成任务的编号集合。

## 运行命令

在本实验目录按顺序执行。每次 `run` 启动一个新的 JVM，顺序执行基线和对照。`reset` 清除输入文件，保留已编译的类。`down` 删除本题的临时目录，证据存放在独立的 `results/` 下。

```sh
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

## 预期现象

- 容量 `6` 时，前两次提交各创建一条核心工作线程，其余六个任务入队。放行前预计启动 `2`、排队 `6`、拒绝 `0`。
- 容量 `2` 时，前两次提交各创建一条核心工作线程，任务 `3` 和 `4` 入队，任务 `5` 和 `6` 触发扩容，任务 `7` 和 `8` 被拒绝。放行前预计启动 `4`、排队 `2`、拒绝 `2`。
- 每组放行后，实际启动和完成任务的集合都应与接纳任务一致。预注册设计给出了否证与超时诊断条件。[预注册设计](design.md)

## 真实运行结果

执行日期为 `2026-12-02`。空环境首跑及清空输入后重跑的逐次提交与最终任务编号一致。首跑 JVM PID 为 `86168`，复位重跑为 `86177`，两轮均正常退出。[空环境首跑](results/executor-01/fresh.txt) · [复位重跑](results/executor-01/after-reset.txt)

| 队列容量 | 放行前池大小 | 已启动任务 | 排队数 | 拒绝任务 | 放行后完成数 |
| --- | ---: | --- | ---: | --- | ---: |
| 6 | 2 | `1、2` | 6 | 无 | 8 |
| 2 | 4 | `1、2、5、6` | 2 | `7、8` | 6 |

两轮均在放行前观察到 `completed=0`，两组放行后均观察到 `terminated=true`。清理核查确认实验临时目录和各次 JVM PID 均已消失，方向保留端口段无监听，`lab-java` 无容器、网络和卷。[清理检查](results/executor-01/cleanup.txt)

## 原理分析

在本题的运行状态下，`execute()` 先按需创建核心工作线程，核心线程数达到后优先入队。尝试入队失败才追加工作线程，池已达上限时由 `AbortPolicy` 抛出 `RejectedExecutionException`。逐次记录显示容量 `6` 组的第 `3` 至 `8` 次提交只增加了队列深度，容量 `2` 组从第 `5` 次提交开始扩容。[Java 21 ThreadPoolExecutor](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/ThreadPoolExecutor.html) · [逐次提交输出](results/executor-01/fresh.txt)

容量 `2` 组的 `started_ids=[1, 2, 5, 6]` 表明任务 `5` 和 `6` 被新增的工作线程直接接手，当时任务 `3` 和 `4` 仍在队列中。FIFO 描述队列内部的取出顺序，整个线程池的任务启动顺序还取决于提交走的是入队还是新建工作线程。[复位重跑](results/executor-01/after-reset.txt)

生产上排查突发积压时，可以一起采集池大小、队列深度和拒绝计数。对比本题两组可见，队列容量影响线程何时扩容，以及同一批突发任务有多少被接纳。真实业务还需测量到达速率、任务执行时长、排队等待和下游并发。当前结果适用于本题版本、固定拒绝策略与任务持续占住线程的单次突发。[预注册设计](design.md) · [空环境首跑](results/executor-01/fresh.txt)

## 面试要点

- 核心线程占满后，`maximumPoolSize` 何时生效？入队失败时才尝试继续扩容。容量 `6` 的队列中已经积压了六个任务，池大小仍为 `2`。[逐次提交和放行前快照](results/executor-01/fresh.txt)
- 同一个池配置为什么出现不同拒绝量？容量 `2` 时，四个线程和两个队列位置都占满，任务 `7` 和 `8` 触发拒绝。容量 `6` 时，这两个任务仍有队列位置。[复位重跑](results/executor-01/after-reset.txt)
- FIFO 队列能保证整个池按任务提交顺序启动吗？排队任务遵守队列的取出顺序，队列已满时，新建线程可能先启动后提交的任务。容量 `2` 组放行前已启动 `5` 和 `6`。[放行前实际任务集合](results/executor-01/fresh.txt)
