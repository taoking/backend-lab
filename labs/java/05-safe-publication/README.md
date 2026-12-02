# Java 05 · Java 内存模型与安全发布

写线程先把普通字段 `payload` 写成 42，再令 `ready=true`。读线程看到 `ready=true` 后，能否读到 42？本题只改变就绪标记的字段声明，比较普通字段与 `volatile` 字段。[预注册设计](design.md)

## 环境配置

实跑环境为 Darwin arm64、macOS 27.3、Eclipse Temurin `21.0.10+7-LTS`。每个分组启动独立 JVM，使用 `-Xms128m -Xmx128m -XX:+UseG1GC`，输出实际 JVM 参数与 PID。只依赖 JDK 与 POSIX shell，无外部库、网络或容器。编译产物和样本配置保存在本目录的 `.lab-data/`。如果设置了 `JAVA_HOME`，脚本使用其中的 `java` 与 `javac`，否则从 `PATH` 查找。[环境记录](results/executor-02/environment.txt) · [实际 JVM 参数](results/executor-02/fresh.txt)

## 测试代码

[SafePublicationLab.java](SafePublicationLab.java) 中，两个状态类共享普通 `int payload` 字段，`ready` 的读写实现一致，唯一变化是其中一组的 `ready` 声明为 `volatile`。每组由一条平台写线程与一条平台读线程执行 8,192 批，每批 128 个独立状态。主线程在启动前建好所有对象，`payload` 和 `ready` 的初始值分别为 0 和 false。

1. 两个工作线程先通过本批专用的启动屏障，再访问本批对象。每批使用独立屏障，防止快线程进入下一批时通过复用的锁影响慢线程当前批次的观察。
2. 写线程正序遍历，在每个对象上先写 `payload=42`，接着写 `ready=true`。
3. 读线程逆序遍历，对每个对象只读一次 `ready`。读到 false 就计入 `not_ready`，读到 true 才读取一次 `payload`，记录 42、0 或其他取值。逆序遍历让两条线程有机会先后到达不同状态。
4. 主线程在两个工作线程完成后汇总。每次等待屏障最多 5 秒，主线程等待每个线程的结果最多 30 秒。超时会以错误退出，后台工作线程随 JVM 终止。

## 运行命令

从仓库根目录执行以下命令。需要显式选择 JDK 时，先将 `JAVA_HOME` 设置为该版本的安装目录。

```sh
cd labs/java/05-safe-publication
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

`up` 编译代码并通过同一入口进行 JDK 版本与启动探针检查。两个 `run` 分别按普通组、`volatile` 组的顺序启动新 JVM。`reset` 删除样本配置并保留编译产物，重新执行 `seed` 后获得相同样本规模。`down` 删除 `.lab-data/`，归档位于 `results/`。[运行入口](run.sh) · [复位重跑输出](results/executor-02/after-reset.txt) · [清理输出](results/executor-02/cleanup.txt)

## 预期现象

- 每组应得到 1,048,576 次观察，其中应包含读到 `ready=true` 的样本。各类计数可以随调度而波动。
- 普通组可能观察到 `ready=true, payload=0`，也可能整轮没有出现这种结果。
- `volatile` 组读到 `ready=true` 时应得到 42。该组出现已就绪但载荷为 0，或任一组出现 0 和 42 之外的载荷，都应保存输出并复核测量与控制变量。[预注册设计](design.md)

## 真实运行结果

实施者 `java-05-executor` 于 2026-12-02 在空环境首跑和复位重跑。下表为正式批次 02，四个分组共 4,194,304 次观察。[空环境首跑](results/executor-02/fresh.txt) · [复位重跑](results/executor-02/after-reset.txt)

| 轮次 | 分组 | PID | 总数 | 未读到就绪 | 已就绪且载荷为 42 | 已就绪且载荷为 0 | 其他载荷 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 空环境首跑 | 普通 | 35086 | 1,048,576 | 524,152 | 524,424 | 0 | 0 |
| 空环境首跑 | `volatile` | 35087 | 1,048,576 | 524,451 | 524,125 | 0 | 0 |
| 复位重跑 | 普通 | 35099 | 1,048,576 | 524,128 | 524,448 | 0 | 0 |
| 复位重跑 | `volatile` | 35101 | 1,048,576 | 525,045 | 523,531 | 0 | 0 |

两轮两组均实际观察到就绪样本，且其中的载荷全部为 42。正式批次确认复位后缺少输入时 `run` 返回 2，重新播种后恢复。执行 `down` 后临时目录已移除，探针和四个分组 JVM 均已退出，归档保留。[计数和 PID 核查](results/executor-02/verification.txt) · [清理输出](results/executor-02/cleanup.txt)

批次 01 的首跑与复位重跑均保留。外层取证命令错误导致清理阶段未调用 `down`，补做清理并核验后，从空环境重跑完整流程形成正式批次。[首批诊断与补做清理](results/executor-01/diagnosis.md)

## 原理分析

按 Java 内存模型，写线程内 `payload=42` 先于 `volatile ready=true`。读线程读到 true 时，同一个 `volatile` 字段上的写与读建立 synchronizes-with 关系。读线程内对标记的读取又先于对载荷的读取。通过 happens-before 的传递性，写入 42 先于读取载荷，因此读线程看到就绪后必须读到 42。[Java SE 21 语言规范 §17.4.4–§17.4.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.4.4) · [对照组实测](results/executor-02/fresh.txt)

在普通组，标记读写之间缺少同步关系。两个工作线程都在本批屏障返回后进行试验，主线程在试验结束后收集结果，这两处同步均未建立同一试验的发布关系。普通组两轮都观察到 0 次旧载荷，这个计数仅描述该 JVM、架构、负载与调度下的实跑结果。普通标记的安全发布保证仍然缺失，各类计数也只用于展示观察类别。[Java SE 21 语言规范 §17.4.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.4.5) · [同步屏障的内存一致性说明](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/CyclicBarrier.html) · [普通组实测](results/executor-02/after-reset.txt)

本题的保证覆盖同一状态的一次发布。工程上采用这种协议时，写线程要先更新所有供读者使用的字段，再更新就绪标记，读线程要先读取该标记并确认就绪。发布后继续修改载荷或重复使用标记时，还需为后续写入设计同步。[Java SE 21 语言规范 §17.4.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.4.5)

## 面试要点

看到 `volatile ready=true` 后，读者可以读取发布前写入的普通字段，因为标记的写读把两条线程内的操作顺序连成了 happens-before 链。[规范](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.4.5) · [实跑计数](results/executor-02/fresh.txt)

- 为什么 `payload` 可以是普通字段？对 `ready` 的 volatile 写读传递了此前对 `payload` 的写入，前提是读者确认了同一次发布。[对照实跑](results/executor-02/after-reset.txt)
- 读到 false 时能推断出什么？本轮只记为未读到就绪，此时读者没有读取载荷。写者可能还没发布，或尚未被该次读取观察到。[测试代码](SafePublicationLab.java) · [分类计数](results/executor-02/fresh.txt)
- 普通组连续两轮都读到 0 次旧载荷，能否把普通标记当作发布协议？安全发布取决于程序是否建立了 happens-before 关系。普通组的零计数仅记录了这两轮的观察结果。[规范](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.4.5) · [两轮原始计数](results/executor-02/verification.txt)

## 独立交接

实施批次 02 的原始记录包含环境、首跑、复位、清理及计数核对。独立复跑时仍使用预注册的样本规模与判据，记录新的 JVM PID，允许各类频次随调度波动。[正式批次环境](results/executor-02/environment.txt) · [核对记录](results/executor-02/verification.txt)
