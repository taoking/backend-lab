# 任务看板

协调者维护方向入口、分派和跨方向资源。每个实验的状态从方向计划的事件推导，运行 `python3 scripts/lab.py` 查看。

| 已开工方向 | 负责人及任务入口 |
| --- | --- |
| MySQL | MySQL Owner · [研究路线](labs/mysql/README.md) · [任务计划](labs/mysql/plan.md) |

## 跨方向任务

- 治理升级 · Lab Director · `lab/governance-01-lifecycle`。基线审计完成，改造角色、计划和门禁，随后在 MySQL 01 串行安排执行、技术审查、干净复跑和验收。以可核验的记录、门禁反例检查及最终报告为交付条件。
- MySQL 01 方向交接分支 `lab/mysql-01-composite-index`，归还后才可分配给下一角色。重型环境无占用。

## 本轮交接

| 工作项 | 写入与资源安排 |
| --- | --- |
| 基线审计与研究设计 | Director 兼任本轮 MySQL Owner，设计提交 7800b20；治理独立审计另走 lab/governance-02-audit |
| MySQL 作者采样 | executor-session 归还 lab/mysql-01-composite-index（be2c767）和 13306；首轮就绪失败与修正存入独立批次 |
| MySQL 技术审查 | review-session 独占 lab/mysql-02-technical-review；验证者待交接后领取干净工作树 |
