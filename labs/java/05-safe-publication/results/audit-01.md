# Java 05 独立审核

decision PASS

审核员 `java-05-auditor`，2026-12-02。审核分支 `lab/java-05-safe-publication`，实施提交 `9f25e8b`，预注册设计 `954f944`。独立复跑前核对了分支、完整提交号和设计差异。设计在两个提交之间没有变更。 [环境与版本](auditor-01/environment.txt) · [预注册设计](../design.md)

## 静态审查

- **控制变量。** 两个状态类都继承普通的 `int payload`，各自的标记读取与写入方法相同，只有 `ready` 字段的 `volatile` 修饰符不同。两个分组分别在新 JVM 中运行，各使用一条写线程和一条读线程、8,192 批、每批 128 个对象。各对象在工作线程启动前创建，字段初值为 0 和 false。入口固定编译目标与 JVM 参数，并清除列明的 JVM 和编译器选项环境变量。 [字段声明与执行循环](../SafePublicationLab.java#L15) · [运行入口](../run.sh#L13)
- **同步边界。** 两个线程在各自从本批屏障返回后才访问本批对象。本地 Temurin 源码确认每个 `CyclicBarrier` 有自己的锁和条件队列。快线程虽然可能在另一线程读完本批前进入下批屏障，但另一线程要先完成本批才能进入下批，因此下批的同步作用于下批的访问。线程启动只发布初始状态，两个 `FutureTask` 把完成结果交给主线程，主线程随后才汇总。普通组的同一对象上没有经由这些机制从写入载荷到读出载荷的 happens-before 链。 [屏障与启动位置](../SafePublicationLab.java#L103) · [CyclicBarrier 内存一致性说明](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/concurrent/CyclicBarrier.html)
- **规则与计数。** 写者先写载荷，再把标记设为 true。读者只读一次标记，看到 true 才读一次载荷。在 `volatile` 组，同一状态的标记写与读建立 synchronizes-with，传递两侧的线程内顺序，因此读者看到 true 后必须读到 42。输入分母按批数乘每批对象数计算，输出通过互斥分类求和。两组都要求有就绪样本和零异常载荷，`volatile` 组另要求零旧载荷。每次屏障等待及结果等待有上限，任一分组失败会保留子进程输出并使整个 `run` 返回错误。 [分类与判据](../SafePublicationLab.java#L123) · [运行返回值](../run.sh#L34) · [Java SE 21 语言规范 §17.4.4–§17.4.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.4.4)

## 独立复跑

Darwin arm64、macOS 27.3、Eclipse Temurin `21.0.10+7-LTS`。首跑前确认本题 `.lab-data/` 不存在、实验 JVM 数为 0。使用仓库五步入口完成首跑和复位重跑，实际 JVM 参数均为 `-Xms128m -Xmx128m -XX:+UseG1GC`。确认 `reset` 删除样本配置且保留编译产物，缺种子时 `run` 返回 2，重新执行 `seed` 后恢复。 [环境](auditor-01/environment.txt) · [首跑原始输出](auditor-01/fresh.txt) · [复位重跑原始输出](auditor-01/after-reset.txt)

| 轮次 | 分组 | PID | 总数 | 未读到就绪 | 已就绪且载荷为 42 | 已就绪且载荷为 0 | 其他载荷 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 首跑 | 普通 | 37167 | 1,048,576 | 524,258 | 524,318 | 0 | 0 |
| 首跑 | `volatile` | 37168 | 1,048,576 | 524,389 | 524,187 | 0 | 0 |
| 复位重跑 | 普通 | 37184 | 1,048,576 | 524,288 | 524,288 | 0 | 0 |
| 复位重跑 | `volatile` | 37185 | 1,048,576 | 524,453 | 524,123 | 0 | 0 |

审核批次共 4,194,304 次观察。包含探针在内的五个 JVM PID 互不重复，也与实施批次的十个 PID 完全不同。`down` 后归档仍在、`.lab-data/` 已删除，实验进程搜索返回零。逐个查询五个审核 PID，均为空并返回 1。 [清理原始输出](auditor-01/cleanup.txt) · [逐组复算与 PID 核验](auditor-01/verification.txt)

## 与实施批次核对

- 实施批次 01 的四个分组满足计数判据。原始清理日志显示外层 shell 将归档目录当作脚本，批次诊断记录当时未调用 `down` 及退出码 126。补做清理的日志确认临时目录和实验 JVM 已清空。该批 4,194,304 次观察保留在历史取证中。 [批次 01 诊断](executor-01/diagnosis.md) · [原始清理错误](executor-01/cleanup.txt) · [补做清理](executor-01/cleanup-recovery.txt)
- 正式实施批次 02 和独立审核批次各有两轮两组，共 8,388,608 次观察。复算确认八个分组的输入、分母、已就绪样本与异常判据均通过。两个组的就绪计数随调度变化。普通组四轮均观察到零旧载荷，缺失的 happens-before 关系仍使其无法保证安全发布。`volatile` 组四轮的就绪样本都读到 42，符合 Java 语言规范。样本频次仅描述本题在此 JDK、架构及调度下的观察。 [正式实施首跑](executor-02/fresh.txt) · [正式实施复位](executor-02/after-reset.txt) · [跨批次独立复算](auditor-01/verification.txt)
- 实施环境记录是在提交实现之前生成，环境日志中的 `954f944` 标识设计基线，无法用它单独校验当时编译的源码内容。独立审核直接在已提交且工作树干净的 `9f25e8b` 上重编译并复跑，受审源码与设计均有明确版本。 [正式实施环境](executor-02/environment.txt) · [独立审核环境](auditor-01/environment.txt)

## 实际检查

| 命令 | 结果 |
| --- | --- |
| `git diff --exit-code 954f944 9f25e8b -- labs/java/05-safe-publication/design.md` | 退出 0，设计保持冻结。 |
| `sh -n labs/java/05-safe-publication/run.sh` | 退出 0。 |
| `./run.sh up` → `seed` → `run` → `reset` → `seed` → `run` → `down` | 在实验目录完成，各步退出 0。额外执行的缺种子检查按预期退出 2。 |
| `python3 labs/java/05-safe-publication/results/auditor-01/verify.py` | 退出 0，12 个归档分组、15 个独立 PID、5 个审核 PID 的退出状态和临时目录清理通过核验。再次运行输出与归档一致。 |
| `python3 scripts/lab.py --base 9f25e8b` 和 `python3 scripts/lab.py` | 退出 0，Java 05 派生为 `AUDITED`。 |
| `git diff --check` 和 `git diff --cached --check` | 退出 0。 |
