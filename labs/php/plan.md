# PHP 任务计划

## 任务、验收与下一步

用户确认使用纯 PHP，按 01 → 02 → 03 逐题实施、独立审核、统筹验收。用户随后指定 04，使用 PHP 与真实 Laravel Octane 验证常驻单例持有请求对象的行为。[研究路线](README.md)维护选题与资料，进度由以下事件表派生。

用户指定推进原立项单的 05「Laravel 队列预约超时与重复执行」。使用真实 Laravel Redis 队列，以 Redis 预约、两次执行的时序与业务写入次数作为证据。[05 运行前设计](05-queue-retry-after/design.md)

用户确认按 PHP 06 → 事务 Outbox 推进。06 复用 05 的短预约，比较直接写入与 MySQL 同事务去重。[06 运行前设计](06-queue-idempotency/design.md)

## 实验事件

```lab-events
01-fpm-worker-queue | PROPOSED | owner | php-owner | README.md
02-opcache-release | PROPOSED | owner | php-owner | README.md
03-zend-cycle-gc | PROPOSED | owner | php-owner | README.md
01-fpm-worker-queue | CONFIRMED | owner | php-owner | 01-fpm-worker-queue/design.md
01-fpm-worker-queue | FAILED | executor | php-01-executor | 01-fpm-worker-queue/results/executor-01/environment.txt,01-fpm-worker-queue/results/executor-01/fresh.txt,01-fpm-worker-queue/results/executor-01/failure.txt,01-fpm-worker-queue/results/executor-01/cleanup.txt
01-fpm-worker-queue | IMPLEMENTED | executor | php-01-executor | 01-fpm-worker-queue/run.sh,01-fpm-worker-queue/experiment.php
01-fpm-worker-queue | FAILED | executor | php-01-executor | 01-fpm-worker-queue/results/executor-02/environment.txt,01-fpm-worker-queue/results/executor-02/fresh.txt,01-fpm-worker-queue/results/executor-02/failure.txt,01-fpm-worker-queue/results/executor-02/cleanup.txt
01-fpm-worker-queue | IMPLEMENTED | executor | php-01-executor | 01-fpm-worker-queue/run.sh,01-fpm-worker-queue/experiment.php
01-fpm-worker-queue | EXECUTED | executor | php-01-executor | 01-fpm-worker-queue/run.sh,01-fpm-worker-queue/README.md,01-fpm-worker-queue/results/executor-03/environment.txt,01-fpm-worker-queue/results/executor-03/fresh.txt,01-fpm-worker-queue/results/executor-03/after-reset.txt,01-fpm-worker-queue/results/executor-03/cleanup.txt
01-fpm-worker-queue | AUDITED | auditor | php-01-auditor | 01-fpm-worker-queue/results/audit-01.md,01-fpm-worker-queue/results/auditor-01/replay.txt,01-fpm-worker-queue/results/auditor-01/environment.txt,01-fpm-worker-queue/results/auditor-01/container-logs.txt,01-fpm-worker-queue/results/auditor-01/cleanup.txt,01-fpm-worker-queue/results/auditor-01/verification.txt
01-fpm-worker-queue | ACCEPTED | coordinator | php-01-coordinator | 01-fpm-worker-queue/results/acceptance.md
02-opcache-release | CONFIRMED | owner | php-owner | 02-opcache-release/design.md
02-opcache-release | FAILED | executor | php-02-executor | 02-opcache-release/results/executor-01/environment.txt,02-opcache-release/results/executor-01/fresh.txt,02-opcache-release/results/executor-01/failure.txt,02-opcache-release/results/executor-01/container-logs.txt,02-opcache-release/results/executor-01/cleanup.txt
02-opcache-release | IMPLEMENTED | executor | php-02-executor | 02-opcache-release/run.sh,02-opcache-release/experiment.php,02-opcache-release/probe.php
02-opcache-release | FAILED | executor | php-02-executor | 02-opcache-release/results/executor-02/environment.txt,02-opcache-release/results/executor-02/fresh.txt,02-opcache-release/results/executor-02/failure.txt,02-opcache-release/results/executor-02/container-logs.txt,02-opcache-release/results/executor-02/cleanup.txt
02-opcache-release | IMPLEMENTED | executor | php-02-executor | 02-opcache-release/run.sh,02-opcache-release/experiment.php,02-opcache-release/probe.php
02-opcache-release | EXECUTED | executor | php-02-executor | 02-opcache-release/run.sh,02-opcache-release/README.md,02-opcache-release/results/executor-03/environment.txt,02-opcache-release/results/executor-03/fresh.txt,02-opcache-release/results/executor-03/after-reset.txt,02-opcache-release/results/executor-03/cleanup.txt
02-opcache-release | AUDITED | auditor | php-02-auditor | 02-opcache-release/results/audit-01.md,02-opcache-release/results/auditor-01/replay.txt,02-opcache-release/results/auditor-01/environment.txt,02-opcache-release/results/auditor-01/container-logs.txt,02-opcache-release/results/auditor-01/cleanup.txt,02-opcache-release/results/auditor-01/verification.txt
02-opcache-release | ACCEPTED | coordinator | php-02-coordinator | 02-opcache-release/results/acceptance.md
03-zend-cycle-gc | CONFIRMED | owner | php-owner | 03-zend-cycle-gc/design.md
03-zend-cycle-gc | EXECUTED | executor | php-03-executor | 03-zend-cycle-gc/run.sh,03-zend-cycle-gc/README.md,03-zend-cycle-gc/results/executor-01/environment.txt,03-zend-cycle-gc/results/executor-01/fresh.txt,03-zend-cycle-gc/results/executor-01/after-reset.txt,03-zend-cycle-gc/results/executor-01/cleanup.txt,03-zend-cycle-gc/results/executor-01/roots-probe.txt
03-zend-cycle-gc | AUDITED | auditor | php-03-auditor | 03-zend-cycle-gc/results/audit-01.md,03-zend-cycle-gc/results/auditor-01/replay.txt,03-zend-cycle-gc/results/auditor-01/environment.txt,03-zend-cycle-gc/results/auditor-01/roots-probe.txt,03-zend-cycle-gc/results/auditor-01/cleanup.txt,03-zend-cycle-gc/results/auditor-01/verification.txt
03-zend-cycle-gc | ACCEPTED | coordinator | php-03-coordinator | 03-zend-cycle-gc/results/acceptance.md
04-octane-worker-request | PROPOSED | owner | php-owner | README.md
04-octane-worker-request | CONFIRMED | owner | php-owner | 04-octane-worker-request/design.md
04-octane-worker-request | IMPLEMENTED | executor | php-04-executor | 04-octane-worker-request/run.sh,04-octane-worker-request/client.py
04-octane-worker-request | FAILED | executor | php-04-executor | 04-octane-worker-request/results/executor-01/environment.txt,04-octane-worker-request/results/executor-01/fresh.txt,04-octane-worker-request/results/executor-01/failure.txt,04-octane-worker-request/results/executor-01/cleanup.txt
04-octane-worker-request | IMPLEMENTED | executor | php-04-executor | 04-octane-worker-request/Dockerfile,04-octane-worker-request/run.sh
04-octane-worker-request | EXECUTED | executor | php-04-executor | 04-octane-worker-request/run.sh,04-octane-worker-request/README.md,04-octane-worker-request/results/executor-02/environment.txt,04-octane-worker-request/results/executor-02/fresh.txt,04-octane-worker-request/results/executor-02/after-reset.txt,04-octane-worker-request/results/executor-02/container-logs.txt,04-octane-worker-request/results/executor-02/cleanup.txt,04-octane-worker-request/results/executor-02/verification.txt
04-octane-worker-request | AUDITED | auditor | php-04-auditor | 04-octane-worker-request/results/audit-01.md,04-octane-worker-request/results/auditor-01/replay.txt,04-octane-worker-request/results/auditor-01/environment.txt,04-octane-worker-request/results/auditor-01/recompute.txt,04-octane-worker-request/results/auditor-01/verification.txt,04-octane-worker-request/results/auditor-01/container-logs.txt,04-octane-worker-request/results/auditor-01/cleanup.txt
04-octane-worker-request | ACCEPTED | coordinator | php-04-coordinator | 04-octane-worker-request/results/acceptance.md
05-queue-retry-after | PROPOSED | owner | php-owner | README.md
05-queue-retry-after | CONFIRMED | owner | php-owner | 05-queue-retry-after/design.md
05-queue-retry-after | FAILED | executor | php-05-executor | 05-queue-retry-after/results/executor-01/environment.txt,05-queue-retry-after/results/executor-01/fresh.txt,05-queue-retry-after/results/executor-01/failure.txt,05-queue-retry-after/results/executor-01/cleanup.txt
05-queue-retry-after | IMPLEMENTED | executor | php-05-executor | 05-queue-retry-after/run.sh,05-queue-retry-after/experiment.php
05-queue-retry-after | FAILED | executor | php-05-executor | 05-queue-retry-after/results/executor-02/environment.txt,05-queue-retry-after/results/executor-02/fresh.txt,05-queue-retry-after/results/executor-02/failure.txt,05-queue-retry-after/results/executor-02/diagnostic.txt,05-queue-retry-after/results/executor-02/cleanup.txt
05-queue-retry-after | IMPLEMENTED | executor | php-05-executor | 05-queue-retry-after/run.sh,05-queue-retry-after/bootstrap/app.php
05-queue-retry-after | FAILED | executor | php-05-executor | 05-queue-retry-after/results/executor-03/environment.txt,05-queue-retry-after/results/executor-03/fresh.txt,05-queue-retry-after/results/executor-03/failure.txt,05-queue-retry-after/results/executor-03/cleanup.txt
05-queue-retry-after | IMPLEMENTED | executor | php-05-executor | 05-queue-retry-after/run.sh,05-queue-retry-after/experiment.php
05-queue-retry-after | EXECUTED | executor | php-05-executor | 05-queue-retry-after/run.sh,05-queue-retry-after/README.md,05-queue-retry-after/results/executor-05/environment.txt,05-queue-retry-after/results/executor-05/fresh.txt,05-queue-retry-after/results/executor-05/after-reset.txt,05-queue-retry-after/results/executor-05/container-logs.txt,05-queue-retry-after/results/executor-05/recompute.txt,05-queue-retry-after/results/executor-05/cleanup.txt
05-queue-retry-after | AUDITED | auditor | php-05-auditor | 05-queue-retry-after/results/audit-01.md,05-queue-retry-after/results/auditor-01/replay.txt,05-queue-retry-after/results/auditor-01/environment.txt,05-queue-retry-after/results/auditor-01/recompute.txt,05-queue-retry-after/results/auditor-01/cleanup.txt
05-queue-retry-after | ACCEPTED | coordinator | php-05-coordinator | 05-queue-retry-after/results/acceptance.md
06-queue-idempotency | PROPOSED | owner | php-owner | README.md
06-queue-idempotency | CONFIRMED | owner | php-owner | 06-queue-idempotency/design.md
06-queue-idempotency | IMPLEMENTED | executor | php-06-executor | 06-queue-idempotency/run.sh,06-queue-idempotency/experiment.php,06-queue-idempotency/schema.sql
06-queue-idempotency | FAILED | executor | php-06-executor | 06-queue-idempotency/results/executor-01/environment.txt,06-queue-idempotency/results/executor-01/fresh.txt,06-queue-idempotency/results/executor-01/failure.txt,06-queue-idempotency/results/executor-01/cleanup.txt
06-queue-idempotency | IMPLEMENTED | executor | php-06-executor | 06-queue-idempotency/run.sh,06-queue-idempotency/experiment.php,06-queue-idempotency/results/executor-02/verification.txt
06-queue-idempotency | FAILED | executor | php-06-executor | 06-queue-idempotency/results/executor-02/environment.txt,06-queue-idempotency/results/executor-02/fresh.txt,06-queue-idempotency/results/executor-02/failure.txt,06-queue-idempotency/results/executor-02/cleanup.txt
06-queue-idempotency | IMPLEMENTED | executor | php-06-executor | 06-queue-idempotency/run.sh,06-queue-idempotency/app/PostLedgerJob.php,06-queue-idempotency/results/executor-03/verification.txt
06-queue-idempotency | EXECUTED | executor | php-06-executor | 06-queue-idempotency/run.sh,06-queue-idempotency/README.md,06-queue-idempotency/results/executor-03/environment.txt,06-queue-idempotency/results/executor-03/fresh.txt,06-queue-idempotency/results/executor-03/after-reset.txt,06-queue-idempotency/results/executor-03/rollback-probe.txt,06-queue-idempotency/results/executor-03/recompute.txt,06-queue-idempotency/results/executor-03/cleanup.txt,06-queue-idempotency/results/executor-03/verification.txt
06-queue-idempotency | AUDITED | auditor | php-06-auditor | 06-queue-idempotency/results/audit-02.md,06-queue-idempotency/results/auditor-02/replay.txt,06-queue-idempotency/results/auditor-02/environment.txt,06-queue-idempotency/results/auditor-02/sql-verify.txt,06-queue-idempotency/results/auditor-02/recompute.txt,06-queue-idempotency/results/auditor-02/cleanup.txt,06-queue-idempotency/results/auditor-02/container-logs.txt,06-queue-idempotency/results/auditor-01/diagnostic.txt
06-queue-idempotency | ACCEPTED | coordinator | php-06-coordinator | 06-queue-idempotency/results/acceptance.md
```

## 待协调

- 01 已签收，完成实施首跑、同实例复位与独立复跑，回环端口 `13700` 已释放。[01 验收](01-fpm-worker-queue/results/acceptance.md)
- 02 已签收，完成实施首跑、同实例复位与独立复跑，回环端口 `13701` 已释放。[02 验收](02-opcache-release/results/acceptance.md)
- 03 已签收，完成实施首跑、同容器复位与独立复跑，项目资源已释放。[03 验收](03-zend-cycle-gc/results/acceptance.md)
- 04 已签收。实施首跑、同容器替换 worker 后复跑、独立新容器复跑均通过，项目资源与回环端口 `13702` 已释放。[04 验收](04-octane-worker-request/results/acceptance.md)
- 05 已签收。首跑、同实例复位及独立新实例共六个对照均通过。Compose `lab-php` 资源已释放，无宿主端口。[05 验收](05-queue-retry-after/results/acceptance.md)

- 06 已签收。三轮均复现重复领取，直接组 2 笔、去重组 1 笔。项目资源已清理。[06 验收](06-queue-idempotency/results/acceptance.md)
