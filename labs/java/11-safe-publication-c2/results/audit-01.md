# Java 11 独立审核

审核员 `java-11-auditor`，2026-12-10，受审提交 `c7da088`。

decision PASS

## 独立复跑与计数

从受审提交用 `git archive` 展开到全新临时目录，执行 `./run.sh up`、`seed`、`run` 各一次，取证后执行 `reset`、`down`。本轮新建实验私有 Maven 仓库，环境为 Darwin arm64、Temurin 21.0.10+7、jcstress 0.16。构建实例 `78b828eb-9c68-48a4-a830-0d83504f7a75`，作者两轮为 `8409b033-a4f8-402f-8a3e-e0559ca8d17f`。两组共同使用 `-af NONE -sc false -c 2 -f 2 -fsm 1 -iters 3 -time 500`。实际计划和完成均为四个 fork，四个通过，失败与软硬错误均为零。 [环境](auditor-01/environment.txt) · [构建](auditor-01/up.txt) · [原始输出](auditor-01/jcstress.txt)

| ready | fork | PID | `0, -1` | `1, 0` | `1, 42` | 总数 |
|---|---:|---:|---:|---:|---:|---:|
| 普通 | 1 | 69507 | 2,146,616 | 76 | 3,298,959 | 5,445,651 |
| 普通 | 2 | 69457 | 2,139,081 | 66 | 3,286,024 | 5,425,171 |
| volatile | 1 | 69412 | 3,046,454 | 0 | 2,091,997 | 5,138,451 |
| volatile | 2 | 69367 | 3,057,183 | 0 | 2,224,628 | 5,281,811 |

逐 fork 加总与 jcstress 自己的汇总一致。普通组共 10,870,822 条，其中 6,585,125 条就绪、142 条旧载荷。volatile 组共 10,420,262 条，其中 4,316,625 条就绪、零旧载荷。两组超过 100,000 条预算，均有就绪样本且只有定义过的输出。作者首轮及复位轮分别复算出 125 和 156 条普通组旧载荷，volatile 组均为零。 [交叉核对](auditor-01/verification.txt)

## 教学有效性（L3 通过）

- **消息传递。** 两组源码的 Actor 顺序一致，只改变标记的 volatile 声明及对应结果分类。四个计数表的 VM 输出分别包含对应 fork 的两个 C2 入口地址，与 HotSpot XML 的 PID、方法签名和入口一一匹配。四个 fork 的 writer、reader 编译 ID 分别为 34、35，ID 按 JVM 解释。生成调用者以 `invokevirtual` 直接进入 Actor，八个 stride caller 均被 CompileCommand 排除编译。目标方法各有一个阻塞编译的普通 C2 入口，结合 `dontinline`、禁用 OSR、换版记录和空反优化日志确认这条执行路径。 [调用字节码](auditor-01/call-sites.txt) · [编译与地址](auditor-01/actor-code.txt) · [交叉核对](auditor-01/verification.txt)
- **字段与指令。** 独立反射核对消息载荷为 `this+0xc`，标记为 `this+0x10`。按 HotSpot 主代码区间核对地址及 AArch64 小端字节，由 clang 和 llvm-objdump 解码，复核全部八个 Actor 版本。普通 writer 在 `+0x034` 以 `strb` 先写标记，在 `+0x038` 才以 `str` 写载荷。普通 reader 用 `ldrb` 读标记，标记为真才走 `ldr`。volatile writer 先在 `+0x030` 写载荷，后在 `+0x03c` 以 `stlrb` release 写标记。volatile reader 在 `+0x038` 以 `ldarb` acquire 读标记，标记为真才在 `+0x044` 读载荷。普通组机器码允许先见到标记再见到旧载荷。volatile 发布保证来自 JMM 的同步边与程序顺序，有限次数的零命中是本轮观测。 [字段偏移](auditor-01/seed.txt) · [Actor 机器码](auditor-01/actor-code.txt)
- **自旋。** 六个交错启动的新 JVM 均以 PID 对齐 stdout、父进程回收记录和 XML。每个 JVM 有一个普通 C2 入口（ID 41），`Spin.main` 被排除编译，无目标换版或反优化记录。两组标记均为 `this+0xc`。普通组在 `+0x02c` 读一次，false 进入 `+0x054 → +0x04c` 的回边，循环只做 safepoint poll，无标记重读。volatile 组将 `this+0xc` 放入 `x10`，回边 `+0x06c → +0x060` 内在 `+0x064` 用 `ldarb` 重读。六个写者均在起点后约 607–616 ms 完成。普通组三次均到 4 秒期限，由父进程 SIGKILL 并回收（`-9`），volatile 组三次正常退出（0.656–0.669 秒）。写者完成且普通回边无字段读取，支持本轮超时归因于读外提。 [运行与回收](auditor-01/fresh.txt) · [进程原始输出](auditor-01/spin-stdout.txt) · [自旋机器码](auditor-01/spin-code.txt) · [反优化日志尺寸](auditor-01/deoptimization-sizes.txt)

取证覆盖本机受控的普通入口 C2。默认分层编译、OSR、其他架构和逐条 CPU 指令执行轨迹均未采样。被 SIGKILL 的 JVM 使用终止前已写出的编译记录和独立反优化日志。归档保留进程原始输出、计数二进制、关键 XML 记录与机器码，文本清理了行尾空白。

## 临时资源清理

设计末段的“无网络监听”表述过宽。实际没有预分配端口，jcstress 协调 JVM PID 69289 在本轮动态监听 `127.0.0.1:63464`，四个实际 fork 的 `ForkedMain` 参数均指向该地址。通过运行中的 `lsof` 捕获监听，运行结束且 `reset` 前确认 PID 和监听消失，`down` 后再次确认无监听。实验目录和已识别的 JVM 均已清理，Java Compose 标签下未发现容器、网络或卷。 [运行中监听](auditor-01/listeners.txt) · [释放核验](auditor-01/cleanup.txt)
