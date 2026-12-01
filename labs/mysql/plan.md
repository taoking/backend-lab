# MySQL 任务计划

本轮已验收 [06 间隙锁与范围插入阻塞](06-gap-locks/README.md)。路线与选题见[方向首页](README.md)，排查问题见[面试索引](interview.md)。

## 06 设计与验收

- 用户已确认沿用 Python 标准库编排 `mysql` CLI，只改变主键范围锁定读事务的隔离级别，比较新主键插入是等待该事务提交，还是能够先提交。实验分支为 `lab/mysql-06-gap-locks`。[预注册设计](06-gap-locks/design.md)
- 实施者和独立审核员各完成空实例首跑与同实例复位重跑。四轮均观察到 RR 下 B 插入 115 时等待 A 提交，RC 下 B 先提交，最终均新增 `(115, 1)`。[实测说明](06-gap-locks/README.md#真实运行结果) · [独立审核](06-gap-locks/results/audit-01.md)
- 统筹者核对十一项门禁、材料指纹与资源释放，签收为 `ACCEPTED`。[验收书](06-gap-locks/results/acceptance.md)

## 02 设计与验收

- 用户已确认沿用 SQL、`mysql` CLI 和 Shell/Make，只改变 `VARCHAR` 订单号比较值的字符串或整数类型。实验分支为 `lab/mysql-02-index-conversion`。[预注册设计](02-index-conversion/design.md)
- 实施者和独立审核员各完成空实例首跑与同实例复位重跑。四轮的两组都返回订单 4200。字符串比较覆盖查找 1 行，整数比较覆盖扫描 10,000 行再过滤至 1 行。[实测结果](02-index-conversion/README.md#真实运行结果) · [独立审核](02-index-conversion/results/audit-01.md)
- 统筹者核对十一项门禁、材料指纹与资源释放，签收为 `ACCEPTED`。[验收书](02-index-conversion/results/acceptance.md)

## 04 设计与验收

- 用户已确认用 Python 标准库编排 `mysql` CLI，固定两个会话的读写和提交顺序，只切换读取事务的隔离级别。实验分支为 `lab/mysql-04-mvcc`。[预注册设计](04-mvcc/design.md)
- 实施者和独立审核员各完成空实例首跑与同实例复位重跑。四轮均观察到 RR `0 → 0`、RC `0 → 1`，A 提交后两组均读到 `1`。[实验说明](04-mvcc/README.md) · [独立审核](04-mvcc/results/audit-01.md)
- 统筹者核对十一项门禁、材料指纹与资源释放，签收为 `ACCEPTED`。[验收书](04-mvcc/results/acceptance.md)

## 05 设计与验收

- 用户已确认 Python 标准库编排 `mysql` CLI，以及同序等待与逆序死锁对照。实验分支为 `lab/mysql-05-locks`。[预注册设计](05-locks/design.md)
- 实施者和独立审核员各完成空实例首跑与同实例复位重跑。四轮均观察到同序等待后双提交、逆序时 B 整笔回滚并由 A 提交。首次实施取证中断单独归档。[实施说明](05-locks/README.md) · [独立审核](05-locks/results/audit-01.md) · [首批诊断](05-locks/results/executor-01/diagnosis.md)
- 统筹者核对十一项门禁、材料指纹与资源释放，签收为 `ACCEPTED`。[验收书](05-locks/results/acceptance.md)

## 03 设计与验收

- 固定 SQL、投影、索引定义、总行数和采样流程，观察优化器能否随命中比例改变访问路径。[01 的已验收基线](01-composite-index/results/acceptance.md)
- 八档各 100,000 行，逐档核对实际命中行及投影指纹，保留统计和完整计划。[预注册设计](03-selectivity/design.md)
- MySQL Owner `mysql-owner-session` 在 `3f5bd52` 冻结设计。独立执行者 `mysql-03-executor-session` 从此基线在 `lab/mysql-03-selectivity-executor` 实现了[五个入口](03-selectivity/README.md#预期与命令)。
- 作者和独立审核员各完成空实例首跑及同实例复位重跑，四轮八档均为非覆盖索引查找。99.9% 档全表扫描预期落空，双方各采集了优化器跟踪。[实测与诊断](03-selectivity/README.md#实测记录) · [独立审核](03-selectivity/results/audit-01.md)
- 统筹者核对十一项门禁、证据指纹和资源释放，签收为 `ACCEPTED`。[验收书](03-selectivity/results/acceptance.md)

## 已验收基线

- [01 复合索引与执行计划](01-composite-index/README.md) 已完成作者采样、独立技术审查与隔离复跑。首列、次列、覆盖与回表对照及其适用范围见[验收书](01-composite-index/results/acceptance.md)。

## 待协调

01–06 均已签收。`lab-mysql` 与 `127.0.0.1:13306` 已释放。

## 实验事件

```lab-events
01-composite-index | PROPOSED | owner | coordinator | README.md
02-index-conversion | PROPOSED | owner | coordinator | README.md
03-selectivity | PROPOSED | owner | coordinator | README.md
04-mvcc | PROPOSED | owner | coordinator | README.md
05-locks | PROPOSED | owner | coordinator | README.md
01-composite-index | DESIGNED | owner | coordinator | 01-composite-index/design.md
01-composite-index | IMPLEMENTED | executor | executor-session | 01-composite-index/Makefile,01-composite-index/seed.sql,01-composite-index/queries.sh,_env/compose.yaml,01-composite-index/README.md
01-composite-index | FAILED | executor | executor-session | 01-composite-index/results/executor-01/environment.txt,01-composite-index/results/executor-01/diagnosis.txt
01-composite-index | IMPLEMENTED | executor | executor-session | _env/compose.yaml,01-composite-index/Makefile,01-composite-index/queries.sh
01-composite-index | EXECUTED | executor | executor-session | 01-composite-index/results/executor-02/fresh.txt,01-composite-index/results/executor-02/after-reset.txt,01-composite-index/results/executor-02/environment.txt,01-composite-index/results/executor-02/cleanup.txt,01-composite-index/README.md
01-composite-index | REVIEWED | reviewer | review-session | 01-composite-index/results/review-01.md
01-composite-index | VERIFIED | verifier | verify-session | 01-composite-index/results/verifier-01/verification.md,01-composite-index/results/verifier-01/replay.txt
01-composite-index | ACCEPTED | director | coordinator | 01-composite-index/results/acceptance.md
03-selectivity | DESIGNED | owner | mysql-owner-session | 03-selectivity/design.md
03-selectivity | IMPLEMENTED | executor | mysql-03-executor-session | 03-selectivity/Makefile,03-selectivity/seed.sql,03-selectivity/sample.py,03-selectivity/README.md
03-selectivity | EXECUTED | executor | mysql-03-executor-session | 03-selectivity/results/executor-01/environment.txt,03-selectivity/results/executor-01/fresh.txt,03-selectivity/results/executor-01/after-reset.txt,03-selectivity/results/executor-01/diagnostic-99900.txt,03-selectivity/results/executor-01/cleanup.txt,03-selectivity/README.md
03-selectivity | REVIEWED | reviewer | mysql-03-reviewer-session | 03-selectivity/results/review-01.md
03-selectivity | AUDITED | auditor | mysql-03-auditor | 03-selectivity/results/audit-01.md,03-selectivity/results/auditor-01/environment.txt,03-selectivity/results/auditor-01/fresh.txt,03-selectivity/results/auditor-01/after-reset.txt,03-selectivity/results/auditor-01/cleanup.txt,03-selectivity/results/auditor-01/diagnostic-99900.txt,03-selectivity/results/auditor-01/verification.txt
03-selectivity | ACCEPTED | coordinator | coordinator | 03-selectivity/results/acceptance.md
05-locks | CONFIRMED | owner | mysql-05-owner | 05-locks/design.md
05-locks | IMPLEMENTED | executor | mysql-05-executor | 05-locks/Makefile,05-locks/compose.yaml,05-locks/seed.sql,05-locks/lock_lab.py,05-locks/README.md
05-locks | FAILED | executor | mysql-05-executor | 05-locks/results/executor-01/diagnosis.md,05-locks/results/executor-01/fresh.txt,05-locks/results/executor-01/cleanup.txt
05-locks | IMPLEMENTED | executor | mysql-05-executor | 05-locks/Makefile,05-locks/lock_lab.py
05-locks | EXECUTED | executor | mysql-05-executor | 05-locks/Makefile,05-locks/README.md,05-locks/results/executor-02/environment.txt,05-locks/results/executor-02/fresh.txt,05-locks/results/executor-02/after-reset.txt,05-locks/results/executor-02/cleanup.txt
05-locks | AUDITED | auditor | mysql-05-auditor | 05-locks/results/audit-01.md,05-locks/results/auditor-01/environment.txt,05-locks/results/auditor-01/fresh.txt,05-locks/results/auditor-01/after-reset.txt,05-locks/results/auditor-01/cleanup.txt,05-locks/results/auditor-01/verification.txt
05-locks | ACCEPTED | coordinator | coordinator | 05-locks/results/acceptance.md
04-mvcc | CONFIRMED | owner | mysql-04-owner | 04-mvcc/design.md
04-mvcc | IMPLEMENTED | executor | mysql-04-executor | 04-mvcc/Makefile,04-mvcc/mvcc.py,04-mvcc/seed.sql,04-mvcc/README.md
04-mvcc | EXECUTED | executor | mysql-04-executor | 04-mvcc/Makefile,04-mvcc/README.md,04-mvcc/results/executor-01/environment.txt,04-mvcc/results/executor-01/fresh.txt,04-mvcc/results/executor-01/after-reset.txt,04-mvcc/results/executor-01/cleanup.txt
04-mvcc | AUDITED | auditor | mysql-04-auditor | 04-mvcc/results/audit-01.md,04-mvcc/results/auditor-01/environment.txt,04-mvcc/results/auditor-01/fresh.txt,04-mvcc/results/auditor-01/after-reset.txt,04-mvcc/results/auditor-01/cleanup.txt,04-mvcc/results/auditor-01/verification.txt
04-mvcc | ACCEPTED | coordinator | coordinator | 04-mvcc/results/acceptance.md
02-index-conversion | CONFIRMED | owner | mysql-02-owner | 02-index-conversion/design.md
02-index-conversion | IMPLEMENTED | executor | mysql-02-executor | 02-index-conversion/Makefile,02-index-conversion/seed.sql,02-index-conversion/queries.sql,02-index-conversion/README.md
02-index-conversion | EXECUTED | executor | mysql-02-executor | 02-index-conversion/Makefile,02-index-conversion/README.md,02-index-conversion/results/executor-01/environment.txt,02-index-conversion/results/executor-01/fresh.txt,02-index-conversion/results/executor-01/after-reset.txt,02-index-conversion/results/executor-01/cleanup.txt
02-index-conversion | AUDITED | auditor | mysql-02-auditor | 02-index-conversion/results/audit-01.md,02-index-conversion/results/auditor-01/environment.txt,02-index-conversion/results/auditor-01/fresh.txt,02-index-conversion/results/auditor-01/after-reset.txt,02-index-conversion/results/auditor-01/cleanup.txt,02-index-conversion/results/auditor-01/verification.txt
02-index-conversion | ACCEPTED | coordinator | coordinator | 02-index-conversion/results/acceptance.md
06-gap-locks | PROPOSED | owner | mysql-06-owner | README.md
06-gap-locks | CONFIRMED | owner | mysql-06-owner | 06-gap-locks/design.md
06-gap-locks | IMPLEMENTED | executor | mysql-06-executor | 06-gap-locks/Makefile,06-gap-locks/compose.yaml,06-gap-locks/seed.sql,06-gap-locks/gap_locks.py,06-gap-locks/README.md
06-gap-locks | FAILED | executor | mysql-06-executor | 06-gap-locks/results/executor-01/diagnosis.md,06-gap-locks/results/executor-01/environment.txt,06-gap-locks/results/executor-01/fresh.txt,06-gap-locks/results/executor-01/cleanup.txt
06-gap-locks | EXECUTED | executor | mysql-06-executor | 06-gap-locks/Makefile,06-gap-locks/README.md,06-gap-locks/results/executor-02/environment.txt,06-gap-locks/results/executor-02/fresh.txt,06-gap-locks/results/executor-02/after-reset.txt,06-gap-locks/results/executor-02/docker-window.txt,06-gap-locks/results/executor-02/cleanup.txt
06-gap-locks | AUDITED | auditor | mysql-06-auditor | 06-gap-locks/results/audit-01.md,06-gap-locks/results/auditor-01/environment.txt,06-gap-locks/results/auditor-01/fresh.txt,06-gap-locks/results/auditor-01/after-reset.txt,06-gap-locks/results/auditor-01/cleanup.txt,06-gap-locks/results/auditor-01/verification.txt
06-gap-locks | ACCEPTED | coordinator | coordinator | 06-gap-locks/results/acceptance.md
```
