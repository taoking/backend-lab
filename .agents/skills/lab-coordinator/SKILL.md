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
3. 按[工作区约定](../../../governance/workflow.md#工作区约定)分配分支、写入范围和资源。

## 子会话设置

分别创建普通、全新的子会话。平台提供 `general-purpose` 类型时使用该类型。关闭上下文继承（当前工具的 `fork_turns="none"` 表示从空白上下文启动），只传本次任务、文件入口、工作树和资源约束。实施者交回写权后，再派发审核。

## 标准调度流程

### 1. 立项与选题确认（主会话）

1. 检查根 [README.md](../../../README.md) 与 [plan.md](../../../plan.md)。首次开启某产品方向时分配一段未占用端口，核对重型环境冲突，按[结论风险](../../../governance/workflow.md#独立复跑与资源)协调正式采样时段。
2. 按 [lab-topic-owner](../lab-topic-owner/SKILL.md) 与用户互动确认本方向候选题目、客户端语言偏好及首题对照方案，落盘 `design.md` 并在方向 `plan.md` 登记 `CONFIRMED` 事件。

### 2. 派发独立实施者（Subagent A）

当本题到达 `CONFIRMED`（或 `DESIGNED`）后，向独立子会话传入以下要素：

- **角色与操作者标识**：`executor` / `<产品>-<序号>-executor`
- **必读规程**：`.agents/skills/lab-executor/SKILL.md`
- **目标实验与设计文件**：`labs/<产品>/<序号-短名>/design.md`
- **可写范围与资源**：仅限 `labs/<产品>/`；说明分配的宿主机端口及 Compose 项目名 `lab-<产品>`
- **交付要求**：完成 `up / seed / run / reset / down` 统一入口、空环境首跑与复位重跑证据（`results/executor-01/`）、中文实验 `README.md`，追加 `EXECUTED` 事件并通过 `python3 scripts/lab.py` 校验，释放全部容器资源后汇报。

### 3. 派发独立审核员（Subagent B）

收到实施者归还后，核对实验资源已释放。向全新的审核子会话传入以下要素：

- **角色与操作者标识**：`auditor` / `<产品>-<序号>-auditor`
- **必读规程**：`.agents/skills/lab-auditor/SKILL.md`
- **受审实验**：`labs/<产品>/<序号-短名>/`
- **可写范围**：仅限本题 `results/auditor-XX/`、`results/audit-XX.md` 及方向 `plan.md` 中的本次审核事件
- **交付要求**：审查控制变量和教学有效性，按设计的风险从干净环境独立复跑，交付报告、原始日志和审核事件。

### 4. 最终门禁签收与学习复盘（主会话）

1. 收到 `AUDITED` 后按[最终质量门禁](../../../governance/workflow.md#最终质量门禁)核验，检查目标实验资源已释放。
2. 运行 `python3 scripts/lab.py --fingerprint labs/<产品>/<序号-短名>` 获取材料指纹，写入 `results/acceptance.md`（包含独立成行的 `decision PASS` 与 `sha256 <指纹>`）。
3. 以 `coordinator` 身份在方向 `plan.md` 追加 `ACCEPTED` 事件，更新方向 `README.md` 与 `interview.md` 证据链接，运行 `python3 scripts/lab.py` 确认退出码为 `0`。
4. 向用户简明复盘本次实验的核心实测结果、原理要点与反直觉现象，询问用户是否想自行改参数动手体验，或继续推进下一题。
