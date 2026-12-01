# 实验流转与验收

方向或综合场景的 `plan.md` 维护当前任务说明、待协调事项及唯一的实验事件表（`lab-events` 代码围栏）。每条事件五列，以 `|` 分隔：`题号 | 目标状态 | 签署角色 | 操作者标识 | 证据路径（相对本 plan.md，多个用逗号分隔）`。事件表只追加不删改，运行 `python3 scripts/lab.py` 自动派生状态并校验完整性。角色职责与提示词入口见 [角色矩阵](roles.md)。

## 标准五步流转（四角色模型）

| 进入状态 | 签署角色 | 移交与准入条件 |
| --- | --- | --- |
| `PROPOSED` | `owner` | 结合工程痛点与既有实验查重，在方向 `README.md` 与 `plan.md` 登记候选题目 |
| `CONFIRMED` | `owner` | **经用户确认选题、客户端技术栈及最小对照变量后**，落盘预注册 `design.md`（写明假设、固定/改变变量、预期与复跑口径） |
| `EXECUTED` | `executor` | 独立实施者实现统一五步入口（`Makefile` 或 `run.sh`），完成空实例首跑、复位重跑与资源清理，归档 `results/executor-XX/` 原始输出与实验 `README.md`（若分步调试也可先记 `IMPLEMENTED` 再记 `EXECUTED`） |
| `AUDITED` | `auditor` | 全新独立审核员完成静态代码/原理审查与干净环境独立复跑，同时归档复跑原始输出（`results/auditor-XX/`）与含 `decision PASS` 的独立审核报告（`results/audit-XX.md`） |
| `ACCEPTED` | `coordinator` | 统筹者逐项核验 11 项最终质量门禁、独立身份与环境零残留，生成含 `decision PASS` 与 `sha256` 材料指纹的 `results/acceptance.md` 签收 |

## 异常退回与历史兼容

- **异常处理**：实施、审核或验收遇阻时，发现者可记录 `FAILED`（执行或复现不符、审查发现阻断缺陷）或 `BLOCKED`（宿主机条件不足无法运行），注明原因、证据与恢复条件。修复后按受影响的最早阶段重新进入 `PROPOSED`、`CONFIRMED`（或 `DESIGNED` / `IMPLEMENTED`），使用新轮次目录（如 `executor-02/`、`auditor-02/`、`audit-02.md`）重新收集下游独立签核，历史批次永久保留。统筹者可用 `SUPERSEDED` 终止废弃提案。
- **存量事件完全兼容**：治理精简前已落盘的历史阶段（`DESIGNED`、`IMPLEMENTED`、`REVIEWED`、`VERIFIED`）及签署角色别名（`director`、`reviewer`、`verifier`）在 `scripts/lab.py` 中保持原样兼容，已验收实验无需改动历史记录；处于 `REVIEWED` 的存量在途实验可直接由独立审核员补齐干净环境复跑并登记 `AUDITED`（或 `VERIFIED`）收尾。

## 最终质量门禁

| 核对项 | 验收所需证据 |
| --- | --- |
| 1 选题确认与假设；2 环境与版本 | 用户确认的范围与 `design.md` 预注册假设；锁定的镜像版本与实测环境记录 |
| 3 清晰实现与命令；4 事前预期 | 代码直观易读，可从 README 直接执行五步入口；预期现象在实跑前明确记录 |
| 5 真实原始证据；6 原理分析 | `results/` 原始输出可定位到具体命令或查询，严格区分实测事实与理论推断 |
| 7 变量控制；8 局限与版本边界 | 基线与对照仅改变目标自变量；说明适用条件、允许漂移的指标及未覆盖边界 |
| 9 静态代码与原理审查；10 干净环境独立复跑 | 独立审核员出具 `audit-XX.md` 并附带其在新实例采集的复跑原始日志及清理核验 |
| 11 工程迁移与面试要点 | 能对应真实生产配置/排障决策，提炼有实测证据支撑的面试核心结论 |

签署验收时，统筹者运行 `python3 scripts/lab.py --fingerprint labs/<产品>/<题号>`，将输出的 `sha256 <摘要>` 原样写入 `results/acceptance.md`（重开复签时依次使用 `acceptance-02.md`），再追加 `ACCEPTED` 事件。合并前运行 `python3 scripts/lab.py --base <基线提交>` 确认历史事件只追加且既有证据未被覆写。完整示例可参考 [MySQL 01 验收书](../labs/mysql/01-composite-index/results/acceptance.md)。
