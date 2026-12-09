# Java 任务计划

[研究路线](README.md) · [面试索引](interview.md)

## 任务、验收与下一步

- 用户已确认 Java 路线顺序及首题，以纯 Java 验证队列容量对线程池扩容和拒绝的影响。[预注册设计](01-thread-pool-saturation/design.md)
- Java 01 已验收。实施和独立审核分别完成空环境首跑与复位重跑，四轮的输入、池配置、逐次提交及放行前后结果逐行一致。运行进程和临时目录已经清理。[验收](01-thread-pool-saturation/results/acceptance.md)
- 本轮用户指定依次推进 Java 02 虚拟线程和 Java 04 堆内存诊断。02 已验收，实施与独立审核合计四轮共 4,608 个正式请求全部成功，JFR 对照均为 0 对 8 个事件，JVM 和端口已释放。[02 验收](02-virtual-threads-io/results/acceptance.md)
- 04 已验收。恢复单写者后，实施和独立审核共四轮、40 个采样点与 8 份堆转储。有界组四批各 128 个存活实例，无界组从 512 增至 2,048 个，清空后均为 0。实验进程和临时目录已清理。[04 验收](04-heap-retention/results/acceptance.md) · [首轮冲突诊断](04-heap-retention/results/executor-01/diagnosis.md)
- 用户确认推进 Java 03，加入 Parallel，沿用纯 Java 和 JDK 21。对照 G1、Parallel 与分代 ZGC，详细展示原理、实测比较与日志读法。[预注册设计](03-gc-collectors/design.md)
- Java 03 已验收。首批分代 ZGC 停顿漏计后修正并重新取证。正式实施和独立审核共六套、18 个 JVM。Parallel 吞吐六套均领先，分代 ZGC 全局停顿最短，批次尾延迟保留排序反例。实验进程与临时目录均已清理。[验收与六套数据](03-gc-collectors/results/acceptance.md) · [独立审核](03-gc-collectors/results/audit-01.md)
- Java 05～09 已按用户确认的顺序验收。各题以纯 Java 和 Temurin JDK 21 实施，分别完成首跑、复位重跑、独立审核及清理。[05 安全发布](05-safe-publication/results/acceptance.md) · [06 并发计数](06-atomic-counter/results/acceptance.md) · [07 上下文清理](07-threadlocal-cleanup/results/acceptance.md) · [08 异步超时](08-future-timeout/results/acceptance.md) · [09 死锁诊断](09-lock-order/results/acceptance.md)

- 用户确认依序开展 Java 10 和 Java 11。Java 10 已签收，Java 11 已在独立审核后签收。

## 实验事件

```lab-events
01-thread-pool-saturation | PROPOSED | owner | java-01-owner | README.md
02-virtual-threads-io | PROPOSED | owner | java-02-owner | README.md
03-gc-collectors | PROPOSED | owner | java-03-owner | README.md
04-heap-retention | PROPOSED | owner | java-04-owner | README.md
01-thread-pool-saturation | CONFIRMED | owner | java-01-owner | 01-thread-pool-saturation/design.md
01-thread-pool-saturation | EXECUTED | executor | java-01-executor | 01-thread-pool-saturation/run.sh,01-thread-pool-saturation/ThreadPoolSaturationLab.java,01-thread-pool-saturation/README.md,01-thread-pool-saturation/results/executor-01/environment.txt,01-thread-pool-saturation/results/executor-01/fresh.txt,01-thread-pool-saturation/results/executor-01/after-reset.txt,01-thread-pool-saturation/results/executor-01/cleanup.txt
01-thread-pool-saturation | AUDITED | auditor | java-01-auditor | 01-thread-pool-saturation/results/audit-01.md,01-thread-pool-saturation/results/auditor-01/environment.txt,01-thread-pool-saturation/results/auditor-01/fresh.txt,01-thread-pool-saturation/results/auditor-01/after-reset.txt,01-thread-pool-saturation/results/auditor-01/cleanup.txt,01-thread-pool-saturation/results/auditor-01/verification.txt,01-thread-pool-saturation/results/auditor-01/missing-seed.txt
01-thread-pool-saturation | ACCEPTED | coordinator | java-01-coordinator | 01-thread-pool-saturation/results/acceptance.md
02-virtual-threads-io | CONFIRMED | owner | java-02-owner | 02-virtual-threads-io/design.md
02-virtual-threads-io | EXECUTED | executor | java-02-executor | 02-virtual-threads-io/run.sh,02-virtual-threads-io/VirtualThreadIo.java,02-virtual-threads-io/PinningProbe.java,02-virtual-threads-io/README.md,02-virtual-threads-io/results/executor-01/environment.txt,02-virtual-threads-io/results/executor-01/fresh.txt,02-virtual-threads-io/results/executor-01/after-reset.txt,02-virtual-threads-io/results/executor-01/cleanup.txt
02-virtual-threads-io | AUDITED | auditor | java-02-auditor | 02-virtual-threads-io/results/audit-01.md,02-virtual-threads-io/results/auditor-01/environment.txt,02-virtual-threads-io/results/auditor-01/fresh.txt,02-virtual-threads-io/results/auditor-01/after-reset.txt,02-virtual-threads-io/results/auditor-01/fresh-jfr-baseline.txt,02-virtual-threads-io/results/auditor-01/fresh-jfr-monitor.txt,02-virtual-threads-io/results/auditor-01/after-reset-jfr-baseline.txt,02-virtual-threads-io/results/auditor-01/after-reset-jfr-monitor.txt,02-virtual-threads-io/results/auditor-01/darwin-ps.txt,02-virtual-threads-io/results/auditor-01/darwin-ps-crosscheck.txt,02-virtual-threads-io/results/auditor-01/verification.txt,02-virtual-threads-io/results/auditor-01/cleanup.txt
02-virtual-threads-io | ACCEPTED | coordinator | java-02-coordinator | 02-virtual-threads-io/results/acceptance.md
04-heap-retention | CONFIRMED | owner | java-04-owner | 04-heap-retention/design.md
04-heap-retention | FAILED | executor | java-04-executor | 04-heap-retention/results/executor-01/diagnosis.md
04-heap-retention | EXECUTED | executor | java-04-executor | 04-heap-retention/run.sh,04-heap-retention/run.py,04-heap-retention/HeapRetentionLab.java,04-heap-retention/HeapDumpReader.java,04-heap-retention/README.md,04-heap-retention/results/executor-02/environment.txt,04-heap-retention/results/executor-02/fresh.txt,04-heap-retention/results/executor-02/after-reset.txt,04-heap-retention/results/executor-02/cleanup.txt,04-heap-retention/results/executor-02/verification.txt
04-heap-retention | AUDITED | auditor | java-04-auditor | 04-heap-retention/results/audit-01.md,04-heap-retention/results/auditor-01/environment.txt,04-heap-retention/results/auditor-01/fresh.txt,04-heap-retention/results/auditor-01/after-reset.txt,04-heap-retention/results/auditor-01/cleanup.txt,04-heap-retention/results/auditor-01/verification.txt
04-heap-retention | ACCEPTED | coordinator | java-04-coordinator | 04-heap-retention/results/acceptance.md
03-gc-collectors | CONFIRMED | owner | java-03-owner | 03-gc-collectors/design.md
03-gc-collectors | FAILED | executor | java-03-executor | 03-gc-collectors/results/executor-01/diagnosis.md,03-gc-collectors/results/executor-01/diagnostic-zgc-pause.txt
03-gc-collectors | EXECUTED | executor | java-03-executor | 03-gc-collectors/run.sh,03-gc-collectors/run.py,03-gc-collectors/GcCollectorsLab.java,03-gc-collectors/README.md,03-gc-collectors/results/executor-02/environment.txt,03-gc-collectors/results/executor-02/fresh.txt,03-gc-collectors/results/executor-02/after-reset.txt,03-gc-collectors/results/executor-02/verification.txt,03-gc-collectors/results/executor-02/cleanup.txt
03-gc-collectors | AUDITED | auditor | java-03-auditor | 03-gc-collectors/results/audit-01.md,03-gc-collectors/results/auditor-01/environment.txt,03-gc-collectors/results/auditor-01/fresh.txt,03-gc-collectors/results/auditor-01/after-reset.txt,03-gc-collectors/results/auditor-01/verification.txt,03-gc-collectors/results/auditor-01/cleanup.txt,03-gc-collectors/results/auditor-01/verify.py
03-gc-collectors | ACCEPTED | coordinator | java-03-coordinator | 03-gc-collectors/results/acceptance.md
05-safe-publication | PROPOSED | owner | java-05-owner | README.md
06-atomic-counter | PROPOSED | owner | java-06-owner | README.md
07-threadlocal-cleanup | PROPOSED | owner | java-07-owner | README.md
08-future-timeout | PROPOSED | owner | java-08-owner | README.md
09-lock-order | PROPOSED | owner | java-09-owner | README.md
05-safe-publication | CONFIRMED | owner | java-05-owner | 05-safe-publication/design.md
05-safe-publication | FAILED | executor | java-05-executor | 05-safe-publication/results/executor-01/diagnosis.md,05-safe-publication/results/executor-01/environment.txt,05-safe-publication/results/executor-01/fresh.txt,05-safe-publication/results/executor-01/after-reset.txt,05-safe-publication/results/executor-01/cleanup.txt,05-safe-publication/results/executor-01/cleanup-recovery.txt
05-safe-publication | EXECUTED | executor | java-05-executor | 05-safe-publication/run.sh,05-safe-publication/SafePublicationLab.java,05-safe-publication/README.md,05-safe-publication/results/executor-02/environment.txt,05-safe-publication/results/executor-02/fresh.txt,05-safe-publication/results/executor-02/after-reset.txt,05-safe-publication/results/executor-02/cleanup.txt,05-safe-publication/results/executor-02/verification.txt
05-safe-publication | AUDITED | auditor | java-05-auditor | 05-safe-publication/results/audit-01.md,05-safe-publication/results/auditor-01/environment.txt,05-safe-publication/results/auditor-01/fresh.txt,05-safe-publication/results/auditor-01/after-reset.txt,05-safe-publication/results/auditor-01/cleanup.txt,05-safe-publication/results/auditor-01/verification.txt
05-safe-publication | ACCEPTED | coordinator | java-05-coordinator | 05-safe-publication/results/acceptance.md
06-atomic-counter | CONFIRMED | owner | java-06-owner | 06-atomic-counter/design.md
06-atomic-counter | EXECUTED | executor | java-06-executor | 06-atomic-counter/run.sh,06-atomic-counter/AtomicCounterLab.java,06-atomic-counter/README.md,06-atomic-counter/results/executor-01/environment.txt,06-atomic-counter/results/executor-01/fresh.txt,06-atomic-counter/results/executor-01/after-reset.txt,06-atomic-counter/results/executor-01/bytecode.txt,06-atomic-counter/results/executor-01/cleanup.txt,06-atomic-counter/results/executor-01/verification.txt
06-atomic-counter | AUDITED | auditor | java-06-auditor | 06-atomic-counter/results/audit-01.md,06-atomic-counter/results/auditor-01/environment.txt,06-atomic-counter/results/auditor-01/fresh.txt,06-atomic-counter/results/auditor-01/after-reset.txt,06-atomic-counter/results/auditor-01/bytecode.txt,06-atomic-counter/results/auditor-01/cleanup.txt,06-atomic-counter/results/auditor-01/verification.txt
06-atomic-counter | ACCEPTED | coordinator | java-06-coordinator | 06-atomic-counter/results/acceptance.md
07-threadlocal-cleanup | CONFIRMED | owner | java-07-owner | 07-threadlocal-cleanup/design.md
07-threadlocal-cleanup | FAILED | executor | java-07-executor | 07-threadlocal-cleanup/results/executor-01/diagnosis.md,07-threadlocal-cleanup/results/executor-01/environment.txt,07-threadlocal-cleanup/results/executor-01/fresh.txt,07-threadlocal-cleanup/results/executor-01/after-reset.txt,07-threadlocal-cleanup/results/executor-01/cleanup.txt
07-threadlocal-cleanup | EXECUTED | executor | java-07-executor | 07-threadlocal-cleanup/run.sh,07-threadlocal-cleanup/ThreadLocalCleanupLab.java,07-threadlocal-cleanup/README.md,07-threadlocal-cleanup/results/executor-02/environment.txt,07-threadlocal-cleanup/results/executor-02/fresh.txt,07-threadlocal-cleanup/results/executor-02/after-reset.txt,07-threadlocal-cleanup/results/executor-02/cleanup.txt
07-threadlocal-cleanup | AUDITED | auditor | java-07-auditor | 07-threadlocal-cleanup/results/audit-01.md,07-threadlocal-cleanup/results/auditor-01/environment.txt,07-threadlocal-cleanup/results/auditor-01/fresh.txt,07-threadlocal-cleanup/results/auditor-01/after-reset.txt,07-threadlocal-cleanup/results/auditor-01/cleanup.txt,07-threadlocal-cleanup/results/auditor-01/verification.txt
07-threadlocal-cleanup | ACCEPTED | coordinator | java-07-coordinator | 07-threadlocal-cleanup/results/acceptance.md
08-future-timeout | CONFIRMED | owner | java-08-owner | 08-future-timeout/design.md
08-future-timeout | EXECUTED | executor | java-08-executor | 08-future-timeout/run.sh,08-future-timeout/FutureTimeoutLab.java,08-future-timeout/README.md,08-future-timeout/results/executor-01/environment.txt,08-future-timeout/results/executor-01/fresh.txt,08-future-timeout/results/executor-01/after-reset.txt,08-future-timeout/results/executor-01/cleanup.txt
08-future-timeout | AUDITED | auditor | java-08-auditor | 08-future-timeout/results/audit-01.md,08-future-timeout/results/auditor-01/environment.txt,08-future-timeout/results/auditor-01/fresh.txt,08-future-timeout/results/auditor-01/after-reset.txt,08-future-timeout/results/auditor-01/cleanup.txt,08-future-timeout/results/auditor-01/verification.txt
08-future-timeout | ACCEPTED | coordinator | java-08-coordinator | 08-future-timeout/results/acceptance.md
09-lock-order | CONFIRMED | owner | java-09-owner | 09-lock-order/design.md
09-lock-order | EXECUTED | executor | java-09-executor | 09-lock-order/run.sh,09-lock-order/LockOrderLab.java,09-lock-order/LockOrderControl.java,09-lock-order/README.md,09-lock-order/results/executor-01/environment.txt,09-lock-order/results/executor-01/fresh.txt,09-lock-order/results/executor-01/after-reset.txt,09-lock-order/results/executor-01/cleanup.txt,09-lock-order/results/executor-01/verify.py,09-lock-order/results/executor-01/verification.txt
09-lock-order | AUDITED | auditor | java-09-auditor | 09-lock-order/results/audit-01.md,09-lock-order/results/auditor-01/environment.txt,09-lock-order/results/auditor-01/fresh.txt,09-lock-order/results/auditor-01/after-reset.txt,09-lock-order/results/auditor-01/cleanup.txt,09-lock-order/results/auditor-01/reconstruct.py,09-lock-order/results/auditor-01/verification.txt
09-lock-order | ACCEPTED | coordinator | java-09-coordinator | 09-lock-order/results/acceptance.md
10-virtual-thread-capacity | PROPOSED | owner | java-10-owner | 10-virtual-thread-capacity/design.md
10-virtual-thread-capacity | CONFIRMED | owner | java-10-owner | 10-virtual-thread-capacity/design.md
10-virtual-thread-capacity | FAILED | executor | java-10-executor | 10-virtual-thread-capacity/results/executor-01/diagnosis.md,10-virtual-thread-capacity/results/executor-01/environment.txt,10-virtual-thread-capacity/results/executor-01/fresh.txt,10-virtual-thread-capacity/results/executor-01/sampler-crosscheck.txt,10-virtual-thread-capacity/results/executor-01/cleanup.txt
10-virtual-thread-capacity | EXECUTED | executor | java-10-executor | 10-virtual-thread-capacity/run.sh,10-virtual-thread-capacity/runner.py,10-virtual-thread-capacity/Capacity.java,10-virtual-thread-capacity/verify.py,10-virtual-thread-capacity/README.md,10-virtual-thread-capacity/results/executor-02/environment.txt,10-virtual-thread-capacity/results/executor-02/fresh.txt,10-virtual-thread-capacity/results/executor-02/after-reset.txt,10-virtual-thread-capacity/results/executor-02/cleanup.txt,10-virtual-thread-capacity/results/executor-02/verification.txt,10-virtual-thread-capacity/results/executor-02/diagnostic.txt,10-virtual-thread-capacity/results/executor-02/docker-background.txt
10-virtual-thread-capacity | AUDITED | auditor | java-10-auditor | 10-virtual-thread-capacity/results/audit-01.md,10-virtual-thread-capacity/results/auditor-01/environment.txt,10-virtual-thread-capacity/results/auditor-01/fresh.txt,10-virtual-thread-capacity/results/auditor-01/after-reset.txt,10-virtual-thread-capacity/results/auditor-01/reconstruction.txt,10-virtual-thread-capacity/results/auditor-01/cleanup.txt
10-virtual-thread-capacity | ACCEPTED | coordinator | java-10-coordinator | 10-virtual-thread-capacity/results/acceptance.md
11-safe-publication-c2 | PROPOSED | owner | java-11-owner | 11-safe-publication-c2/design.md
11-safe-publication-c2 | CONFIRMED | owner | java-11-owner | 11-safe-publication-c2/design.md
11-safe-publication-c2 | FAILED | executor | java-11-executor | 11-safe-publication-c2/results/executor-01/diagnosis.md,11-safe-publication-c2/results/executor-01/fresh.txt,11-safe-publication-c2/results/executor-01/diagnostic.txt,11-safe-publication-c2/results/executor-01/cleanup.txt
11-safe-publication-c2 | EXECUTED | executor | java-11-executor | 11-safe-publication-c2/run.sh,11-safe-publication-c2/README.md,11-safe-publication-c2/results/executor-02/after-reset-actors.txt,11-safe-publication-c2/results/executor-02/after-reset-callers.txt,11-safe-publication-c2/results/executor-02/after-reset-spin.txt,11-safe-publication-c2/results/executor-02/after-reset.txt,11-safe-publication-c2/results/executor-02/call-sites.txt,11-safe-publication-c2/results/executor-02/cleanup.txt,11-safe-publication-c2/results/executor-02/environment.txt,11-safe-publication-c2/results/executor-02/fresh-actors.txt,11-safe-publication-c2/results/executor-02/fresh-callers.txt,11-safe-publication-c2/results/executor-02/fresh-spin.txt,11-safe-publication-c2/results/executor-02/fresh.txt,11-safe-publication-c2/results/executor-02/verification.txt
11-safe-publication-c2 | AUDITED | auditor | java-11-auditor | 11-safe-publication-c2/results/audit-01.md,11-safe-publication-c2/results/auditor-01/jcstress.txt,11-safe-publication-c2/results/auditor-01/actor-code.txt,11-safe-publication-c2/results/auditor-01/call-sites.txt,11-safe-publication-c2/results/auditor-01/spin-code.txt,11-safe-publication-c2/results/auditor-01/fresh.txt,11-safe-publication-c2/results/auditor-01/verification.txt,11-safe-publication-c2/results/auditor-01/listeners.txt,11-safe-publication-c2/results/auditor-01/cleanup.txt
11-safe-publication-c2 | ACCEPTED | coordinator | java-11-coordinator | 11-safe-publication-c2/results/acceptance.md
```

## 待协调

Java 10 已验收。万级虚拟线程组达到 10,000 在途，平台线程组到达本机原生线程限制。[验收](10-virtual-thread-capacity/results/acceptance.md) Java 11 已验收。三轮普通组共命中 423 次旧载荷，volatile 组零命中，机器码解释见[验收](11-safe-publication-c2/results/acceptance.md)。[两题范围](../../plan.md#已确认的下一阶段)

Java 10 派工采用空白实施与审核会话，各派发一次，实施保留首批采样失败并自行修正。两条已完成子线程索引合计 2,780,305 token，含缓存输入，主会话用量未计入。

Java 11 派工采用空白实施与审核会话，各派发一次。实施保留首批取证脚本错误和修复证据。两条已完成子线程索引合计 4,489,243 token，含缓存输入，主会话用量未计入。
