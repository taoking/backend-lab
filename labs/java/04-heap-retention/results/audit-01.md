# Java 04 独立审核

审核员 `java-04-auditor`，审核日期 `2026-12-02`（UTC+08:00），受审提交 `3d10b92e2259518df955b64b4c3b1f5dd88c734b`。

decision PASS

## 静态审查

| 核查项 | 复核要点 |
| --- | --- |
| 对照与控制变量 | 两组依次在全新的 JVM 中执行相同的单线程写入，使用同一个静态 `LinkedHashMap`、递增唯一键和每对象独立的 4096 字节数组。两组分别传入容量 128 和 0，其余 JVM 参数、负载及采样路径一致。每批写入函数返回后，管道握手让负载等待下一条命令，诊断指向本次启动的 JVM PID。[设计](../design.md) · [负载实现](../HeapRetentionLab.java) · [执行入口](../run.py) |
| 诊断证据 | 每批和清空后按顺序执行 `GC.run`、`GC.heap_info`、`GC.class_histogram`，日志含 G1 回收记录及目标类原始行。第四批调用 `GC.heap_dump`，离线解析器从 HPROF 中读取静态字段值、条目引用、对象 ID、数组长度和标记的 GC Root。全堆已用、包装对象浅层字节、按输入模型计算的数组载荷各有独立口径。[解析器](../HeapDumpReader.java) · [Java 21 jcmd](https://docs.oracle.com/en/java/javase/21/docs/specs/man/jcmd.html) |
| 运行入口与适用范围 | 五步入口在实验目录内操作，目录锁保护每条命令，超时或退出时清理本次负载进程。复位清除种子、转储及运行记录，保留编译类和已校验的 JAR。依赖与重型二进制位于本题临时目录。报告的诊断结果取自指定版本、固定堆和合成强引用负载。[入口](../run.sh) · [说明](../README.md) |

## 干净环境独立复跑

复跑前确认 `.lab-data` 不存在、无实验 JVM，以原生 Eclipse Temurin `21.0.10+7-LTS` 启动。对下载的 NetBeans HPROF 读取库另算 SHA-256，与设计一致。首跑、复位重跑均通过，独立轮的四个负载 JVM PID 与启动时间均区别于实施者。四份独立 HPROF 在复位或清理前各记录文件长度、`JAVA PROFILE 1.0.2` 文件头和独立 SHA-256，文件长度与 `jcmd` 的转储报告一致。[环境](auditor-01/environment.txt) · [独立首跑](auditor-01/fresh.txt) · [复位](auditor-01/after-reset.txt)

| 检查点 | 有界存活实例 | 持续保留存活实例 | 有界全堆已用（KiB） | 持续保留全堆已用（KiB） |
| --- | ---: | ---: | ---: | ---: |
| 第 1 批 | 128 | 512 | 2035 | 3621 |
| 第 2 批 | 128 | 1024 | 2035 | 5759 |
| 第 3 批 | 128 | 1536 | 2035 | 7889 |
| 第 4 批 | 128 | 2048 | 2035 | 10035 |
| 清空后 | 0 | 0 | 1512 | 1527 |

从有效实施批次和独立日志复算，共核对 8 个负载 JVM、40 个诊断检查点和 8 份堆转储，表中数值在四轮一致。每个 JVM 的 G1 日志含 5 次显式诊断 Full GC、5 次类直方图触发的 Full GC 和 1 次堆转储触发的 Full GC。第四批目标包装类的浅层字节为 2048 和 32768，样本数组长 4096 字节，按负载模型对应 512 KiB 与 8 MiB 的数组内容。清空后 `GC.class_histogram` 成功且均无目标类行。[独立复算](auditor-01/verification.txt) · [实施首跑](executor-02/fresh.txt) · [实施复位](executor-02/after-reset.txt)

按记录中的对象 ID 对接引用边，八份转储均可沿 `sticky class → appClass → HeapRetentionLab.CACHE → LinkedHashMap.head → Entry.value → Payload` 到达实际代表实例。清空缓存后目标实例消失，与该强引用路径一致。并发写入中断批次另有诊断记录，本次比对使用正式首跑和复位证据。[独立引用链](auditor-01/fresh.txt#L90) · [首轮冲突诊断](executor-01/diagnosis.md)

`down` 退出 0。临时目录已清理，探针和四个负载 JVM 均查无进程，`jps` 无本实验 JVM，指定 Compose 项目标签下的容器、网络、卷均为空。实验为本地管道，无监听端口。[清理检查](auditor-01/cleanup.txt)

## 检查命令

| 命令 | 结果 |
| --- | --- |
| `./run.sh up`、`seed`、`run`、`reset`、`seed`、`run`、`down` | 全部退出 0，`up` 内的 `javac --release 21 -Xlint:all -Werror` 通过。 |
| `sh -n labs/java/04-heap-retention/run.sh`、Python `compile()` | Shell 与 Python 语法均通过。 |
| `python3 -` | 原始日志复算通过；40 个采样值、8 份堆转储及引用边证据一致。 |
| `python3 -B -m unittest discover -s scripts -v` | 10 项通过。 |
| `python3 scripts/lab.py --base 3d10b92`、`git diff --check`、`git diff --cached --check` | 门禁与补丁检查均通过。 |
