# Java 任务计划

[研究路线](README.md) · [面试索引](interview.md)

## 任务、验收与下一步

- 用户已确认 Java 路线顺序及首题，以纯 Java 验证队列容量对线程池扩容和拒绝的影响。[预注册设计](01-thread-pool-saturation/design.md)
- Java 01 已验收。实施和独立审核分别完成空环境首跑与复位重跑，四轮的输入、池配置、逐次提交及放行前后结果逐行一致。运行进程和临时目录已经清理。[验收](01-thread-pool-saturation/results/acceptance.md)
- Java 01 已完成实施者首跑和复位重跑，队列容量 `6` 的两轮均启动 `2`、排队 `6`、拒绝 `0`，容量 `2` 的两轮均启动 `4`、排队 `2`、拒绝 `2`。已清理运行资源，等待独立审核。[实验说明](01-thread-pool-saturation/README.md)
- 虚拟线程、GC 和堆内存泄漏按路线顺序候选，每题另行确认具体对照。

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
```

## 待协调

首题使用原生 JVM，无共享服务。方向端口段见[研究路线](README.md)。
