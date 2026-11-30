# 任务看板

协调者维护方向入口、分派和跨方向资源。每个实验的状态从方向计划的事件推导，运行 `python3 scripts/lab.py` 查看。

| 已开工方向 | 负责人及任务入口 |
| --- | --- |
| MySQL | MySQL Owner · [研究路线](labs/mysql/README.md) · [任务计划](labs/mysql/plan.md) |

## 跨方向任务

- 治理升级 · Lab Director · `lab/governance-01-lifecycle`。交付记录见[治理升级报告](history.md#治理升级交付)。下一次跨方向任务由协调者按[专题路线](governance/research.md)分派。
- MySQL 01 方向交接分支 `lab/mysql-01-composite-index`；分派与归还见下表。重型环境无占用。

## 本轮交接

| 工作项 | 写入与资源安排 |
| --- | --- |
| 基线审计与研究设计 | Director 兼任本轮 MySQL Owner，设计提交 7800b20；治理独立审计另走 lab/governance-02-audit |
| MySQL 作者采样 | executor-session 归还 lab/mysql-01-composite-index（be2c767）和 13306；首轮就绪失败与修正存入独立批次 |
| MySQL 技术审查 | review-session 已归还 lab/mysql-02-technical-review（1c3f76a） |
| MySQL 隔离验证 | verify-session 已归还 lab/mysql-03-independent-replay（18188b9）、13306 及临时实例；Director 的签署见方向计划 |
| MySQL 03 实现与作者采样 | Director 分派 `mysql-03-executor-session`，冻结基线 `3f5bd52`，独立分支 `lab/mysql-03-selectivity-executor`、工作树 `../backend-lab-mysql-03-executor`，写入限 `labs/mysql/`。交付五个入口、八档空实例首跑与同实例复位证据、清理记录。 |
| MySQL 03 运行窗口 | 2026-12-01 00:46（新加坡时间）确认 Redis 本轮容器已释放，`lab-mysql` 无遗留资源且 `127.0.0.1:13306` 空闲。项目与端口交执行者独占，实跑预计 30 分钟。作者归还并审查通过后，再为独立验证者安排串行窗口。 |
