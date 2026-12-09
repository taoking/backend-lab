# Java 11 · 安全发布与 C2 自旋

普通 `ready` 缺少发布顺序约束，两轮的 C2 机器码都先写标记再写载荷，jcstress 共观测到 `125 + 156 = 281` 次就绪后仍读到旧载荷。 [预注册设计](design.md) · [首轮](results/executor-02/fresh.txt) · [复位轮](results/executor-02/after-reset.txt)

## 环境与运行

Darwin arm64、Temurin 21.0.10+7、Maven 和 Xcode 命令行工具。Maven 编译并运行 jcstress 0.16 的注解处理器，依赖下载、生成代码、测试输出和物件都在本题 `.lab-data/`。`up` 用实际 jcstress 入口列出两组测试作为就绪探针。jcstress 0.16 的 fork 协议临时使用 `127.0.0.1` 动态端口。实验无需固定端口、容器或外部服务。 [环境](results/executor-02/environment.txt) · [构建、依赖和首轮命令](results/executor-02/fresh.txt)

在本题目录执行以下命令。每次 `run` 后如需保留完整临时输出，请在 `reset` 或 `down` 前归档。

```sh
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

`seed` 创建空轮次目录，并在独立 JVM 核对字段偏移。jcstress 在测试时构造各自的状态实例。每个自旋试次启动新 JVM。`reset` 移除轮次目录并保留同一构建实例和依赖。`down` 删除实验临时目录。 [运行入口](run.sh) · [调度及取证](runner.py)

## 测试代码与判据

- 消息传递中，写者先写 `payload=42` 再写 `ready=true`，读者只读一次 `ready`，见到 true 才读载荷。两组共同运行，固定每组两 fork、每 fork 三次 500 ms 采样、CPU 预算为 2，关闭绑核和按 Actor 拆分编译。单组单轮必须至少有 100,000 条和一条就绪样本。volatile 组出现 `1, 0` 或任一组出现未定义输出均触发失败。 [普通 Actor](src/main/java/lab/PlainMessage.java) · [volatile Actor](src/main/java/lab/VolatileMessage.java)
- 自旋中，两组交错，每轮各三个子 JVM。放行起点后写者等待 600 ms，写入 true 后打时间戳。父进程从启动子进程前计时，4 秒期限到便发送 SIGKILL 并回收。普通组预期写者完成但读者超时，且循环回边内无目标字段读取。volatile 组预期重复读取并退出。 [自旋程序](src/main/java/lab/Spin.java)

## 真实运行结果

2026-12-10 在同一构建实例完成空目录首轮及复位轮。两轮各有四个成功的 jcstress fork，无软错误或硬错误。

| 轮次 | ready | 未就绪 `0, -1` | 就绪但读零 `1, 0` | 就绪且读 42 `1, 42` | 总数 |
| --- | --- | ---: | ---: | ---: | ---: |
| 首轮 | 普通 | 4,225,149 | 125 | 6,307,628 | 10,532,902 |
| 首轮 | volatile | 6,407,895 | 0 | 3,950,927 | 10,358,822 |
| 复位 | 普通 | 4,318,553 | 156 | 6,439,473 | 10,758,182 |
| 复位 | volatile | 6,204,909 | 0 | 4,051,513 | 10,256,422 |

两轮全部 12 个自旋写者在共同起点后约 611 ms 写完。普通组 6/6 在父进程 4 秒期限耗尽后以 SIGKILL 回收，volatile 组 6/6 正常退出，从父进程启动计时约 0.669–0.677 秒。两个轮次均覆盖同样的生命周期。 [首轮读数](results/executor-02/fresh.txt) · [复位读数](results/executor-02/after-reset.txt) · [清理核验](results/executor-02/cleanup.txt)

## 机制与执行路径

对同一组实际统计 fork 取证。两组四个 Actor 都以 `compileonly` 限定编译范围，`dontinline` 隔离 Actor，`-Xcomp -Xbatch -XX:-TieredCompilation -XX:-UseOnStackReplacement` 使首次进入阻塞等待普通入口 C2 编译。生成的任务代码直接调用 Actor。每个方法按 PID、签名、编译 ID、入口和地址范围核对，另外用每个 fork 独有的两个代码地址与该 fork 的逐组计数相连。相同的约束用于自旋方法，其他 Java 方法留在解释器，避免 caller 包含另一份内联循环。C2 的 native wrapper 可以出现在日志中。 [实际调用指令](results/executor-02/call-sites.txt) · [首轮 caller 排除记录](results/executor-02/fresh-callers.txt) · [复位 caller 排除记录](results/executor-02/after-reset-callers.txt)

本机 HotSpot 无 hsdis，先检查 `[MachCode]` 中每行起始地址和主代码区间，把 AArch64 小端字节逐四字节还原为 `.inst`，再用 `xcrun clang -arch arm64` 和 `xcrun llvm-objdump -d --disassemble-zeroes` 解码。逐条核对对象偏移和机器字，分支目标以对象偏移显示，运行时地址是主代码区间起点加偏移。 [解码脚本](decode.py)

- 消息传递的对象字段偏移为 `payload +0xc`、`ready +0x10`。普通 writer 的机器码在 `+0x034` 用 `strb` 先写 ready，在 `+0x038` 才用 `str` 写载荷，顺序与 Java 源码相反，允许读者在两次存储之间见到就绪和旧载荷。普通 reader 用 `ldrb` 读标记。volatile writer 在 `+0x030` 先存载荷，再用 `stlrb` release 写标记，reader 在 `+0x038` 用 `ldarb` acquire 读标记，见到 true 再读载荷。两轮 8 个实际统计 JVM 的 16 个 Actor 方法版本均覆盖。 [首轮 Actor 机器码](results/executor-02/fresh-actors.txt) · [复位 Actor 机器码](results/executor-02/after-reset-actors.txt)
- 自旋的 `ready` 字段偏移为 `+0xc`。普通入口在 `+0x02c` 只读一次。读到 false 后，`+0x054 → +0x04c` 回边只执行线程 safepoint poll，循环中没有再读对象字段。volatile 入口把 `this + 0xc` 放入 `x10`，`+0x06c → +0x060` 回边内的 `+0x064` 每轮用 `ldarb` 重读。12 个实际 JVM 的普通入口均核对，日志中未记录目标方法换版或反优化。 [首轮自旋机器码](results/executor-02/fresh-spin.txt) · [复位自旋机器码](results/executor-02/after-reset-spin.txt) · [逐版本核对](results/executor-02/verification.txt)

在 Java 内存模型中，对 volatile 标记的写入 synchronizes-with 随后的 volatile 读取，结合各线程程序顺序，使已发布的普通载荷写 happens-before 读者的载荷读取。普通标记没有这条同步边。 [JLS 17.4.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.4.5)

## 局限

采样次数和命中率受架构、C2 编译参数、调度和负载影响。实验覆盖本机 Temurin 的普通入口 C2，未测默认分层编译、OSR 或其他体系结构。普通组即使零旧值也仍有数据竞争。volatile 组零旧值是实测，顺序保证来自 Java 内存模型。证据通过执行入口约束、编译日志及实跑输出关联版本，未逐条跟踪处理器指令。被 SIGKILL 的 JVM 来不及关闭 XML 文件，保留终止前已写出的编译、机器码和独立的反优化日志；实际终止取自父进程回收结果。

## 面试要点

- 标记上的 volatile 写和随后的 volatile 读如何保护普通载荷？发布与读取两侧的程序顺序通过 volatile 同步边连接。 [JLS 17.4.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.4.5)
- 如何区分写者来不及运行与循环未重新读取？核对写者完成时间、父进程截止状态和本次编译的回边目标。 [首轮运行](results/executor-02/fresh.txt) · [首轮回边](results/executor-02/fresh-spin.txt)
- 普通组仅凭零旧值能判断安全吗？不能，有限采样只能说明当时的观测次数。 [消息传递判据](design.md#消息传递)

## 独立交接

[方向实施事件](../plan.md)链接首批取证故障和修复后批次。独立审核需从干净环境复跑，逐一核对 Actor 版本、统计预算、自旋回边及清理。
