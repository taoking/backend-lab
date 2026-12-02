# Java 02 · 虚拟线程与阻塞 I/O

同样数量的并发 TCP 请求，改用虚拟线程后会占用多少操作系统线程？当下游只有 32 个工作线程时，吞吐和 P99 会怎样变化？本实验还单独验证 JDK 21 持有 monitor 时的 pinning。[预注册设计](design.md)

## 环境配置

本次使用 Darwin arm64、Eclipse Temurin `21.0.10+7-LTS` 和 G1。各 JVM 均使用 `-Xms64m -Xmx128m -XX:ActiveProcessorCount=4`，两类客户端的 JVM 都设置虚拟线程调度器并行度和最大池大小为 4。下游是独立 Java 进程，监听 `127.0.0.1:13520`，固定 32 个平台工作线程，收到请求后等待 100 ms，再回传一个固定字节。连接超时 2 秒、读取超时 3 秒，客户端每臂截止时间 20 秒。[环境实录](results/executor-01/environment.txt) · [JVM 与监听信息](results/executor-01/fresh.txt)

## 测试代码

- [VirtualThreadIo.java](VirtualThreadIo.java) 使用同一个每任务线程执行器接口，只切换平台线程工厂和虚拟线程工厂。每波任务准备好后同时放行，全部结束后再开始下一波。并发 16 档按平台、虚拟顺序运行，并发 128 档顺序相反。每臂启动新客户端 JVM，做一波预热、四波正式采样。
- 请求时延从建立连接开始计到收到并校验回包。P99 使用成功请求时延的 nearest-rank，吞吐以四波成功总数除以各波放行至全部完成的时间之和。并发档内两组按相同口径取样。预热结束后测操作系统线程空闲基线，正式波次用 `/bin/ps -M -o pid= -p PID` 约每 20 ms 计线程行，以最大样本值报告峰值。采样线程和 JVM 自身线程也计入总数。
- [PinningProbe.java](PinningProbe.java) 启动 8 个虚拟线程，各睡眠 150 ms。对照组仅增加一个包住睡眠的 `synchronized`，每个任务持有自己的 monitor。JFR 记录持续至少 20 ms 的 `jdk.VirtualThreadPinned` 事件及其堆栈。

## 运行命令

在本实验目录执行。需要 macOS、JDK 21 和可用的回环端口。可通过 `JAVA_HOME` 指定 JDK。临时编译产物和二进制录制均保存在本题 `.lab-data/`。

```sh
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

`up` 编译后经真实 TCP 请求确认就绪。`seed` 写入并发和采样波次参数。`reset` 保留下游 JVM，归零计数并删除种子和录制。`down` 校验下游命令行归属，停止该 JVM 并删除本题临时目录。

## 预期现象

同一并发档内，两组完成相同数量的请求，且下游活跃工作线程不超过 32。并发 128 时，预期虚拟线程用更少的底层线程维持请求在途。吞吐和 P99 实测后比较。Pinning 子实验预期基线无实验事件，持有 monitor 的对照出现可定位到睡眠的事件。[预注册设计](design.md)

## 真实运行结果

2026-12-02 完成空环境首跑和复位重跑。下游 JVM PID 为 `93985`，两轮各启动 4 个 TCP 客户端和 2 个 pinning 探针 JVM。每档各臂的正式请求均完整成功，16 档每臂 64 个、128 档每臂 512 个。下游接纳和完成的计数与客户端一致，峰值活跃工作线程分别为 16 和 32。[首跑](results/executor-01/fresh.txt) · [复位重跑](results/executor-01/after-reset.txt)

| 并发 | 每请求线程 | TCP 成功数每轮 | 客户端空闲线程数 | 客户端峰值线程采样 | 吞吐量（请求/秒） | P99（ms） |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 16 | 平台 | 64 | 21 | 42 | 143.769–144.131 | 110.987–111.896 |
| 16 | 虚拟 | 64 | 30 | 32 | 143.166–143.856 | 111.006–111.850 |
| 128 | 平台 | 512 | 24 | 154 | 292.538–294.564 | 429.032–432.463 |
| 128 | 虚拟 | 512 | 30 | 33 | 290.159–294.005 | 427.268–431.845 |

Pinning 每组每轮均完成 8 个任务。基线两轮都是 0 个实验事件，整体用时约 161 ms。持有私有 monitor 的对照两轮各有 8 个事件，堆栈包含 `Thread.sleep` 与本实验任务，整体用时约 312–320 ms。[首跑 JFR 文本](results/executor-01/fresh.txt) · [复位 JFR 文本](results/executor-01/after-reset.txt)

日志包含从放行算起的每波正式区间、请求时延、线程样本及 JFR 事件。结束后，全部实验 JVM、`.lab-data/`、监听端口以及实验项目的容器、网络和卷都为空。[清理结果](results/executor-01/cleanup.txt)

## 原理分析

阻塞 TCP 读取时，平台线程组仍占用各请求的底层线程。JDK 21 的虚拟线程在本例的套接字等待中可以让出载体线程，128 档的客户端线程峰值样本从 154 降至 33。两组的下游峰值都达到 32，吞吐接近，P99 在两轮中交替高低。按 128 个请求、32 个下游工作线程和每请求 100 ms 的等待估算，单波接近四轮处理时间，和实测约 0.43 秒的高尾相符。这个结果约束在回环 TCP、合成等待、指定 JDK 和采样间隔内。[Java 21 虚拟线程](https://docs.oracle.com/en/java/javase/21/core/virtual-threads.html) · [每波与下游计数](results/executor-01/fresh.txt)

JDK 21 在虚拟线程持有 monitor 时发生阻塞，会固定它的载体线程。对照使用独立 monitor，排除了共享锁串行这一解释。4 条载体线程运行 8 个固定任务，耗时接近两轮 150 ms。不同 JDK 版本应按对应实现与 JFR 重新实测。[Java 21 虚拟线程](https://docs.oracle.com/en/java/javase/21/core/virtual-threads.html) · [复位 JFR 文本](results/executor-01/after-reset.txt)

## 面试要点

- 虚拟线程为什么适合高并发阻塞 I/O？此处每请求仍用一个线程，等待期间载体可继续承载其他虚拟线程。128 并发时客户端峰值采样为 33，对应平台线程组为 154。[实测](results/executor-01/fresh.txt)
- 用虚拟线程后为何还能看到延迟接近？并发 128 下固定 32 个下游工作线程，两组均达到处理上限，排队仍留在相同的下游。生产选型时需一起看下游活跃量、队列、完成率及调用端时延。[实测](results/executor-01/after-reset.txt)
- 怎么定位 JDK 21 pinning？开启带阈值和堆栈的 `jdk.VirtualThreadPinned`，让采到的事件定位到锁与阻塞点。本题两个分组的事件数稳定为 0 和 8。[JFR 事件与堆栈](results/executor-01/fresh.txt)
