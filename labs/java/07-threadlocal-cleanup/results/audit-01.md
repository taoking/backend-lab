# Java 07 独立审核

decision PASS

审核员 `java-07-auditor`，2026-12-02。受审分支 `lab/java-07-threadlocal-cleanup`，实施提交 `e7e2e64`，设计提交 `628495a`。实施前后的设计一致。审核从干净的方向工作树启动，留存设计、说明、脚本与源码的 SHA-256。 [预注册设计](../design.md) · [受审环境](auditor-01/environment.txt)

## 静态审查

- 两组各启动一个新 JVM，固定 Temurin 版本、JVM 参数、单平台线程执行器、合成请求标识和提交顺序。分组只切换 A 的 `finally` 是否调用 `remove()`。脚本逐组检查 JVM 退出结果。 [入口](../run.sh#L14) · [分组与任务 A](../ThreadLocalCleanupLab.java#L31)
- A 设置上下文后抛出预设异常。主线程限时等待并核查 Future 状态、异常类型及消息，然后才提交 B。B 直接读取上下文，把第一次读值写入日志，最后在两组都执行自己的清理。程序用 `Thread` 对象身份核实 A 与 B 的工作线程复用，线程 ID 供日志复核。 [任务 A、B 与断言](../ThreadLocalCleanupLab.java#L45) · [Future 异常核查](../ThreadLocalCleanupLab.java#L90) · [Java 21 Future](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/Future.html#get(long,java.util.concurrent.TimeUnit))
- `remove()` 作用于调用线程，清理后的首次 `get()` 重新取默认初始值 `null`。工作线程退出由 `awaitTermination` 和限时 `join` 分别核实。实测覆盖此执行器的异常任务与紧随其后的首次读取。长期堆保留需另测对象可达性与存活量。 [退出核查](../ThreadLocalCleanupLab.java#L105) · [实验说明](../README.md#原理分析) · [Java 21 ThreadLocal](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/ThreadLocal.html)

## 独立复跑

Darwin arm64、Eclipse Temurin `21.0.10+7-LTS`。首跑前 `.lab-data` 不存在，实验 JVM 扫描为空。本题为纯 Java，无容器或监听端口要求。复位删除种子并保留 class，复位前后 class SHA-256 一致，重新播种还原同一请求标识。 [环境](auditor-01/environment.txt) · [首跑](auditor-01/fresh.txt) · [复位重跑](auditor-01/after-reset.txt)

| 轮次 | 分组 | JVM PID | A、B 线程 ID | B 首次读取 |
| --- | --- | ---: | --- | --- |
| 首跑 | 基线 | 49639 | 20、20 | `request-A-001` |
| 首跑 | 清理 | 49640 | 20、20 | `null` |
| 复位重跑 | 基线 | 49650 | 20、20 | `request-A-001` |
| 复位重跑 | 清理 | 49651 | 20、20 | `null` |

审核批次四组均为 A 的 Future `FAILED`（`IllegalStateException`，消息 `request-a-failed`），B 的 Future `SUCCESS`，且 `same_worker=true`。与正式实施批次 `executor-02` 核对八组阶段顺序、异常与读值，结果一致。两批次的两个探针和八个分组对应十个不同的 JVM PID。`executor-01` 保留为首批 PID 取证诊断。 [实施首跑](executor-02/fresh.txt) · [实施复位](executor-02/after-reset.txt) · [跨批次复算](auditor-01/verification.txt) · [首批诊断](executor-01/diagnosis.md)

审核四组均记录执行器已终止、线程已 join 且无存活。执行 `down` 后，`.lab-data` 不存在，逐一查询探针及四组 PID 均无进程，实验类名扫描为空。 [清理原始记录](auditor-01/cleanup.txt)

## 实际检查

| 命令 | 结果 |
| --- | --- |
| `git diff --exit-code 628495a e7e2e64 -- labs/java/07-threadlocal-cleanup/design.md` 和 `sh -n labs/java/07-threadlocal-cleanup/run.sh` | 均退出 0，设计一致，脚本语法通过。 |
| 实验目录下 `./run.sh up` → `seed` → `run` → `reset` → `seed` → `run` → `down` | 七步均退出 0，空环境与清理核查通过。 |
| `python3 -` 复算原始日志 | 首次只检索复位文件中的哈希，修正为跨首跑与复位文件按命令切分后退出 0，核实八组结果、两次复位与十个 PID。 |
| `python3 scripts/lab.py --base e7e2e64`、`python3 scripts/lab.py`、`git diff --check`、`git diff --cached --check` | 均退出 0，Java 07 派生为 `AUDITED`。 |
