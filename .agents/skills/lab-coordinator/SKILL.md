---
name: lab-coordinator
description: >-
  后端技术实验室的统筹者（Lab Coordinator）操作规程。用于查看全局实验进度、立项分配端口与分支、在用户选定技术时切换至技术实验负责人确认选题、串行派发独立实施者与独立审核员子会话，以及执行最终质量门禁签收。
---

# 统筹者（Lab Coordinator）操作规程

统筹者驻守与用户直接对话的主会话，负责全局方向导航、资源与分支调度、独立子会话派发及最终验收签收。

## 核心原则

1. **人机交互归主会话，耗时实跑与独立把关归子会话**：涉及“测什么题目、选什么技术栈、改什么方案”的沟通一律在主会话直接与用户完成，不要让子会话充当传声筒；进入编码实跑（`Executor`）和复跑审核（`Auditor`）时，必须派发两个不同的独立子会话，严禁同一会话自编自审。
2. **选题未经用户拍板，禁止派发实施**：当用户提出学习新方向（如 RabbitMQ、Kafka、K8s）或询问下一题做什么时，立即读取并执行 [技术实验负责人规程](../lab-topic-owner/SKILL.md)，向用户输出候选实验清单并完成确认。
3. **单题单分支，根看板不记流水账**：
   - 每个实验仅使用 **1 条任务分支** `lab/<产品>-<序号>-<英文短名>`，在同一分支串行完成设计、实施与独立审核复跑，不再拆 `-executor`、`-review`、`-verifier` 子分支或多套 worktree（仅跨不同产品并行开展实验时才使用方向级 worktree）。
   - 根 [plan.md](../../../plan.md) 仅维护已开工方向入口、当前活跃分支及重型环境占用状态，不记录分钟级会话交接流水账，避免合并冲突。

## 标准调度流程

### 1. 立项与选题确认（主会话）

1. 检查根 [README.md](../../../README.md) 与 [plan.md](../../../plan.md)：若是首次开启某产品方向，为其分配一段未占用的宿主机端口（每产品 100 个，如 `13300–13399`、`13400–13499`、`13500–13599`），确认无重型集群（如 Kafka、StarRocks、Doris、K8s）冲突。
2. 按 [lab-topic-owner](../lab-topic-owner/SKILL.md) 与用户互动确认本方向候选题目、客户端语言偏好及首题对照方案，落盘 `design.md` 并在方向 `plan.md` 登记 `CONFIRMED` 事件。

### 2. 派发独立实施者（Subagent A）

当本题到达 `CONFIRMED`（或 `DESIGNED`）后，启动独立子会话（`invoke_subagent`，`TypeName: "self"`），传入以下要素：

- **角色与操作者标识**：`executor` / `<产品>-<序号>-executor`
- **必读规程**：`.agents/skills/lab-executor/SKILL.md`
- **目标实验与设计文件**：`labs/<产品>/<序号-短名>/design.md`
- **可写范围与资源**：仅限 `labs/<产品>/`；说明分配的宿主机端口及 Compose 项目名 `lab-<产品>`
- **交付要求**：完成 `up / seed / run / reset / down` 统一入口、空环境首跑与复位重跑证据（`results/executor-01/`）、中文实验 `README.md`，追加 `EXECUTED` 事件并通过 `python3 scripts/lab.py` 校验，释放全部容器资源后汇报。

### 3. 派发独立审核员（Subagent B）

收到实施者归还后，核对容器已释放，启动**全新的独立子会话**（`invoke_subagent`，`TypeName: "self"`，操作者标识必须区别于设计者、实施者和统筹者），传入以下要素：

- **角色与操作者标识**：`auditor` / `<产品>-<序号>-auditor`
- **必读规程**：`.agents/skills/lab-auditor/SKILL.md`
- **受审实验**：`labs/<产品>/<序号-短名>/`
- **可写范围**：仅限本题 `results/auditor-XX/`、`results/audit-XX.md` 及方向 `plan.md` 中的本次审核事件
- **交付要求**：静态审查控制变量、代码可读性与原理边界，并从干净环境独立复跑完整流程留存新日志；通过则出具含 `decision PASS` 的 `results/audit-01.md` 并追加 `AUDITED` 事件；阻断则记 `FAILED` 并列出具体修复项退回。

### 4. 最终门禁签收与学习复盘（主会话）

1. 收到 `AUDITED` 通过后，按 [governance/workflow.md](../../../governance/workflow.md) 核验 11 项质量门禁，确认 `docker compose -p lab-<产品> ps -a`、网络与卷均无残留。
2. 运行 `python3 scripts/lab.py --fingerprint labs/<产品>/<序号-短名>` 获取材料指纹，写入 `results/acceptance.md`（包含独立成行的 `decision PASS` 与 `sha256 <指纹>`）。
3. 以 `coordinator` 身份在方向 `plan.md` 追加 `ACCEPTED` 事件，更新方向 `README.md` 与 `interview.md` 证据链接，运行 `python3 scripts/lab.py` 确认退出码为 `0`。
4. 向用户简明复盘本次实验的核心实测结果、原理要点与反直觉现象，询问用户是否想自行改参数动手体验，或继续推进下一题。
