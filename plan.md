# 任务看板

协调者维护方向入口、分派和跨方向资源。每个实验的状态从方向计划的事件推导，运行 `python3 scripts/lab.py` 查看。

| 已开工方向 | 负责人及任务入口 |
| --- | --- |
| MySQL | MySQL Owner · [研究路线](labs/mysql/README.md) · [任务计划](labs/mysql/plan.md) |
| Redis | Redis Owner · [研究路线](labs/redis/README.md) · [任务计划](labs/redis/plan.md) |

## 跨方向任务

- 治理升级 · Lab Director · `lab/governance-01-lifecycle`。交付记录见[治理升级报告](history.md#治理升级交付)。下一次跨方向任务由协调者按[专题路线](governance/research.md)分派。
- MySQL 01 方向交接分支 `lab/mysql-01-composite-index`；分派与归还见下表。重型环境无占用。
- Redis 01 分支 `lab/redis-01-value-size-latency` 已验收。作者采样与独立复跑串行使用的 `lab-redis` 和 `127.0.0.1:13479` 已释放。

## 本轮交接

| 工作项 | 写入与资源安排 |
| --- | --- |
| 基线审计与研究设计 | Director 兼任本轮 MySQL Owner，设计提交 7800b20；治理独立审计另走 lab/governance-02-audit |
| Redis 01 作者采样 | Director 兼任 Redis Owner，冻结设计 69532e1。分派给 redis-executor-session，在 Redis 独立工作树仅写 `labs/redis/`，交五个入口、空实例与复位实测、清理和交接证据。资源窗口从分派起至归还。 |
| Redis 01 技术审查 | redis-executor-session 已归还 `39b336b`，Compose 项目与 13479 已释放。分派 redis-review-session 审查 `39b336b`，仅写本题审查记录和对应事件，使用静态检查窗口。 |
| Redis 01 隔离复跑 | redis-review-session 已归还静态审查 `bf3f684`。分派 redis-verifier-session 从审查后的基线在新工作树复跑，写入本题新一批原始日志、验证报告和事件。独占 `lab-redis` 与 13479 至归还。 |
| Redis 01 验收 | redis-verifier-session 已归还 `9722272` 并释放运行资源。Director 在 `047ef19` 签收。证据见[最终验收](labs/redis/01-value-size-latency/results/acceptance.md)。 |
| MySQL 作者采样 | executor-session 归还 lab/mysql-01-composite-index（be2c767）和 13306；首轮就绪失败与修正存入独立批次 |
| MySQL 技术审查 | review-session 已归还 lab/mysql-02-technical-review（1c3f76a） |
| MySQL 隔离验证 | verify-session 已归还 lab/mysql-03-independent-replay（18188b9）、13306 及临时实例；Director 的签署见方向计划 |
