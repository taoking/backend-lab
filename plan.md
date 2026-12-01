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
| MySQL 03 实现与作者采样 | Director 分派 `mysql-03-executor-session`，冻结基线 `3f5bd52`，独立分支 `lab/mysql-03-selectivity-executor`、工作树 `../backend-lab-mysql-03-executor`，写入限 `labs/mysql/`。执行者已归还写权，作者提交 `b47fcef` 已并入任务分支 `lab/mysql-03-selectivity`（`8dc68a4`）。交付见[两轮实测与诊断](labs/mysql/03-selectivity/README.md#实测记录)。 |
| MySQL 03 运行窗口 | 2026-12-01 00:46（新加坡时间）确认 Redis 本轮容器已释放，向执行者独占交付 `lab-mysql` 与 `127.0.0.1:13306`，预计 30 分钟。00:52 核对归还，项目容器、网络、卷均为空，13306 无监听。审查交回时再次确认资源空闲。下一次窗口交独立验证者，预计 30 分钟，开跑前再核对资源。 |
| MySQL 03 独立技术审查 | Director 分派 `mysql-03-reviewer-session`，交接基线 `80903b9`，受审实现 `56b692d`、作者证据 `b47fcef`，独立分支 `lab/mysql-03-selectivity-review`、工作树 `../backend-lab-mysql-03-review`。审查者已归还写权，审查提交 `f38e6b6` 已并入任务分支（`ad68f09`）。本阶段离线完成，详见[审查结果与隔离复跑判据](labs/mysql/03-selectivity/results/review-01.md)。下一阶段为独立隔离复跑。 |
| MySQL 03 独立隔离复跑 | Director 分派 `mysql-03-verifier-session`，交接基线 `7ea75ff`，受审实现 `56b692d`，独立分支 `lab/mysql-03-selectivity-verifier`、工作树 `../backend-lab-mysql-03-verifier`。写入限本题验证证据及方向计划中的验证事件。交付新实例首跑与复位轮的八档原始输出、端点诊断、独立核对与清理记录。2026-12-01 12:07（新加坡时间）确认 `lab-mysql` 无遗留资源、13306 无监听且无活跃容器，开放约 30 分钟的 `lab-mysql` / `127.0.0.1:13306` 独占窗口。 |
| MySQL 03 复跑重新交接 | 12:13 首个验证会话未确认接手，Director 已结束该会话。重新核对验证工作树仍为干净的 `7ea75ff`，项目容器、网络、卷均为空，13306 无监听。沿用该工作树与范围，将同一项目和端口独占交给 `mysql-03-verifier-retry-session`，预计约 30 分钟。 |
| MySQL 03 本地验证会话 | 12:16 第二个验证会话仍未确认接手。Director 结束该会话并确认工作树和实例环境空闲，改由 `mysql-03-verifier-local-session` 接手。本地会话确认接手后，启动终端工具两次返回 `gRPC code-mode host timed out waiting for session opening response`，尝试直接终端执行时会话也无法启用工具。12:25 已结束本地进程并收回窗口。复跑未启动，验证工作树仍为干净的 `7ea75ff`，`lab-mysql` 容器、网络、卷均为空，13306 无监听。最近完成阶段为 `REVIEWED`，待独立会话能够执行终端命令后重新分派。 |
