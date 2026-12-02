# Java 06 独立审核

decision PASS

审核员 `java-06-auditor`，2026-12-02。受审分支 `lab/java-06-atomic-counter`，实施提交 `6ffab94`，预注册提交 `70a0fc3`。在干净工作树上按原入口编译复跑。两提交间的设计文件差异为空，受审设计、说明、脚本和源码的 SHA-256 已留档。 [受审环境](auditor-01/environment.txt) · [预注册设计](../design.md)

## 静态审查

- 两组只改变计数器实现。固定零初值、4 个平台线程、每线程 100,000 次、共同起跑门闩和 JVM 参数。脚本逐组启动新 JVM，有一组失败就返回失败。计数回调外的循环一致，完成量由每个线程用局部变量累计，循环结束才写入独占数组槽位。主线程 `join()` 后读取结果，校验总量、最终值范围及原子组精确值。 [运行入口](../run.sh#L14) · [分组与线程代码](../AtomicCounterLab.java#L56)
- `volatile` 写对同一字段在同步顺序中随后的读建立 happens-before，两线程仍可在任一写入发生前读到相同值，再分别写回加一后的同一值。起跑闩锁只控制放行，`join()` 让主线程看到工作线程已完成的动作。原子组通过一次 `incrementAndGet()` 完成整个读改写。 [两种计数实现](../AtomicCounterLab.java#L13) · [Java SE 21 语言规范 §17.4.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.4.5) · [CountDownLatch](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/CountDownLatch.html) · [AtomicInteger.incrementAndGet](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/atomic/AtomicInteger.html#incrementAndGet())
- 独立反汇编与实施批次的正文逐行相同。`volatile` 组的 `increment()` 包含 `getfield`、`iconst_1`、`iadd`、`putfield`，原子组通过 `invokevirtual` 调用 `AtomicInteger.incrementAndGet()`。这些证据支持 class 文件中的操作边界，原子性由 API 契约保证。本实验未采集具体线程交错、JIT 机器码或性能指标，差额随调度变化。 [独立反汇编](auditor-01/bytecode.txt) · [原理与边界](../README.md#原理分析)

## 干净环境复跑

Darwin arm64、macOS 27.3、Eclipse Temurin `21.0.10+7-LTS`。首跑前确认 `.lab-data/` 不存在，实验 JVM 数为零。四个分组实际参数均为 `-Xms128m -Xmx128m -XX:+UseG1GC`，各有四个线程，每个线程完成 100,000 次更新。`reset` 后种子已清除，编译产物仍在，重建的种子值与首跑相同。 [环境与干净度](auditor-01/environment.txt) · [首跑原始输出](auditor-01/fresh.txt) · [复位重跑原始输出](auditor-01/after-reset.txt)

| 轮次 | 更新方式 | JVM PID | 总完成量 | 最终计数 | 差额 |
| --- | --- | ---: | ---: | ---: | ---: |
| 首跑 | `volatile count++` | 43325 | 400,000 | 262,439 | 137,561 |
| 首跑 | `AtomicInteger.incrementAndGet()` | 43326 | 400,000 | 400,000 | 0 |
| 复位重跑 | `volatile count++` | 43338 | 400,000 | 287,280 | 112,720 |
| 复位重跑 | `AtomicInteger.incrementAndGet()` | 43339 | 400,000 | 400,000 | 0 |

实施批次的 `volatile` 组少计 129,701、100,266，审核批次少计 137,561、112,720。两批的四轮原子组均为 400,000。独立复算覆盖八个分组，共 3,200,000 次更新。两批含就绪探针共十个 PID，互不重复，各分组启动时刻也不同。实施环境日志的 Git 值标识编译时的设计基线，独立审核明确对应已提交实现。 [实施首跑](executor-01/fresh.txt) · [实施复位](executor-01/after-reset.txt) · [实施环境](executor-01/environment.txt) · [跨批次复算](auditor-01/verification.txt)

`down` 后临时目录不存在，审核归档可读取，实验进程扫描为零，逐一查询探针及四个分组 PID 均为空。实验仅使用本地 JVM 和临时目录。 [清理原始记录](auditor-01/cleanup.txt)

## 实际检查

| 命令 | 结果 |
| --- | --- |
| `git diff --exit-code 70a0fc3 6ffab94 -- labs/java/06-atomic-counter/design.md` 和 `sh -n labs/java/06-atomic-counter/run.sh` | 均退出 0，设计一致，脚本语法通过。 |
| 实验目录下 `./run.sh up` → `seed` → `run` → `reset` → `seed` → `run` → `down` | 各步退出 0。清理后额外检查缺种子的 `run` 与未就绪的 `seed`，均按预期退出 2。 |
| `javap -classpath .lab-data/classes -p -c`（两个计数实现）和 `python3 -`（跨批次复算） | 均退出 0，确认反汇编正文一致、计数与 PID 判据通过。初次辅助 `diff` 的正则在本机无效，改用 Python 逐行核对成功。 |
| `python3 scripts/lab.py --base 6ffab94` 和 `python3 scripts/lab.py` | 均退出 0，Java 06 派生为 `AUDITED`。 |
| `git diff --check` 和 `git diff --cached --check` | 均退出 0。 |
