# Java 06 · 并发计数与丢失更新

共享计数已声明为 `volatile`，为什么 400,000 次自增之后仍可能得到更小的值？本题对照 `volatile int` 的 `count++` 与 `AtomicInteger.incrementAndGet()`。[预注册设计](design.md)

## 环境配置

实测使用 Darwin arm64 和 Eclipse Temurin `21.0.10+7-LTS`。准备 JDK 21 的 `java`、`javac` 和 `javap`，可通过 `JAVA_HOME` 或 `PATH` 选择 JDK。两组 JVM 参数均为 `-Xms128m -Xmx128m -XX:+UseG1GC`，无需容器、端口或外部库。临时输入和编译产物在本题的 `.lab-data/`，`up` 编译代码并在新 JVM 中对两种计数器各执行一次单线程自增。[实测环境](results/executor-01/environment.txt) · [就绪日志](results/executor-01/fresh.txt)

## 测试代码

[计数对照程序](AtomicCounterLab.java)和[五步入口](run.sh)共用同一套工作线程逻辑。每组启动一个新 JVM，计数从 0 开始。4 个平台线程全部就绪后由一个闩锁共同放行，每线程执行 100,000 次自增。线程在循环中用局部变量记录完成次数，结束时写入各自的数组槽位。主线程逐一 `join()` 后汇总完成量并读最终计数。唯一实验变量是自增实现。

## 运行命令

从仓库根目录执行。生命周期入口按顺序运行。

```sh
cd labs/java/06-atomic-counter
./run.sh up
./run.sh seed
./run.sh run
"${JAVA_HOME:+$JAVA_HOME/bin/}javap" -classpath .lab-data/classes -p -c \
    'AtomicCounterLab$VolatileCounter' 'AtomicCounterLab$AtomicCounter'
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

`seed` 写入固定的线程数和更新次数。每次 `run` 按 `volatile`、`atomic` 的顺序启动 JVM，并输出 PID、启动时刻、实际 JVM 参数和计数。两种 JVM 都在各自组结束时退出。`reset` 删除输入并保留编译产物，随后由 `seed` 重建相同输入。`down` 删除整个临时目录。

## 预期现象

每组必须完成 400,000 次更新，`AtomicInteger` 组的最终计数必须等于完成量。`volatile` 组可能低于完成量，差额受线程交错影响。某一轮差额为 0，只说明该轮没有观察到丢失更新。[预期与复跑判据](design.md#预期与复跑判据)

## 真实运行结果

2026-12-02，实施者 `java-06-executor` 完成空环境首跑和复位重跑。四组的计数初值均为 0，每组的 4 个线程各完成 100,000 次更新。

| 轮次及原始输出 | 自增实现 | JVM PID | 总完成量 | 最终计数 | 差额 |
| --- | --- | ---: | ---: | ---: | ---: |
| [首跑](results/executor-01/fresh.txt) | `volatile count++` | 41682 | 400,000 | 270,299 | 129,701 |
| 首跑 | `AtomicInteger.incrementAndGet()` | 41683 | 400,000 | 400,000 | 0 |
| [复位重跑](results/executor-01/after-reset.txt) | `volatile count++` | 41694 | 400,000 | 299,734 | 100,266 |
| 复位重跑 | `AtomicInteger.incrementAndGet()` | 41695 | 400,000 | 400,000 | 0 |

复位后确认输入已删除、编译产物仍在。最终清理确认 `.lab-data/` 不存在，四个分组 JVM 和就绪探针的 PID 均已退出，归档仍可读取。[清理记录](results/executor-01/cleanup.txt) · [计数和 PID 核对](results/executor-01/verification.txt)

## 原理分析

`volatile` 写与随后对同一字段的 `volatile` 读之间有 happens-before 关系。如果两个线程在任一写入发生前都读到了 7，随后双方都会写回 8。各次读写都符合 `volatile` 的可见性规则，交错后的两次自增合起来只让计数增加了 1。[Java SE 21 语言规范 §17.4.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.4.5)

```text
时刻    线程 A        线程 B        共享 count
1       读取 7                      7
2                     读取 7        7
3       计算 8        计算 8        7
4       写入 8                      8
5                     写入 8        8
```

`javap -c` 在 `volatile` 组显示 `getfield` 读字段、`iadd` 加一、`putfield` 写字段。对照组先读取计数器引用，再调用 `AtomicInteger.incrementAndGet()`，由这个 API 完成一次原子的读改写。反汇编展示 class 文件中的操作边界。判断 JIT 最终生成的 CPU 指令需要另外采集机器码。两次样本只能说明这组条件下发生了丢失，其差额随调度变化。[反汇编原文](results/executor-01/bytecode.txt) · [原子自增 API](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/atomic/AtomicInteger.html#incrementAndGet())

## 面试要点

`volatile` 为字段读写提供可见性，`count++` 的读改写依然可以与其他线程交错。共享整数需要精确自增时，可使用 `AtomicInteger.incrementAndGet()`。[两种自增的字节码](results/executor-01/bytecode.txt) · [两组首跑](results/executor-01/fresh.txt)

- 为什么主线程已经 `join()`，计数还会偏小？`join()` 让工作线程完成的动作对主线程可见，工作线程之间此前依然可能相互覆盖写入。[复位重跑](results/executor-01/after-reset.txt) · [Java SE 21 语言规范 §17.4.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.4.5)
- 改用 `AtomicInteger` 之后，先 `get()` 再 `set(old + 1)` 就够了吗？这个写法仍有分开的读和写。这里通过一个原子更新方法覆盖整个读改写。[对照反汇编](results/executor-01/bytecode.txt) · [原子自增 API](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/atomic/AtomicInteger.html#incrementAndGet())
