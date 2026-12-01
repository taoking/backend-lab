# 角色与权限矩阵

项目围绕**“辅助工程师按技术方向逐个动手吃透原理”**运作，采用 **用户 + 四个 AI 角色** 的协同模型。主会话负责与用户互动立项和最终统筹验收；编码实跑与复跑把关分别交由两个独立的子会话完成，同一方向同一时刻仅有一位写者。具体流转与签核条件见 [实验流转与验收](workflow.md)。

| 角色与可执行规程 | 触发时机与核心职责 | 产出与可写范围 | 质量红线与禁止行为 |
| --- | --- | --- | --- |
| **User（用户 / 学习决策者）** | 指定要开启的技术方向（如 RabbitMQ），确认验证哪些题目、先后顺序及客户端技术栈；按需复盘或动手改参数体验 | 口头或选项拍板确认立项范围与验收偏好 | 不被 AI 内部流程架空选题权 |
| **Coordinator（统筹者）**<br>[lab-coordinator](../.agents/skills/lab-coordinator/SKILL.md) | 驻守主会话；维护全局索引、分配端口段与单题分支；在选题确认后串行派发独立实施者与独立审核员；最后核验门禁并签收 | 根目录公共文件、模板、脚本、根看板；收尾时写入本题 `results/acceptance.md`、方向索引与 `ACCEPTED` 事件 | 核对独立会话身份、材料指纹与容器零残留，缺项退回；严禁代替实施者造结果或代替独立审核员自审 |
| **Topic Owner（技术实验负责人）**<br>[lab-topic-owner](../.agents/skills/lab-topic-owner/SKILL.md) | 用户点名某项技术或筹备新题时在主会话激活；结合 [选题地图](research.md) 拆解 3～5 个候选实验，向用户提交《立项确认单》并互动敲定方案 | 本方向 `README.md`、`plan.md`、`interview.md`、本题 `design.md` 及 `PROPOSED` / `CONFIRMED` 事件 | **未经用户明确确认严禁擅自冻结设计开跑**；验收口径必须可证伪；不包办编码实施与独立审核 |
| **Executor（实验实施者）**<br>[lab-executor](../.agents/skills/lab-executor/SKILL.md) | 独立子会话接手已确认的 `design.md`；实现直观易读的测试代码与五步入口，完成空环境首跑、复位重跑与资源清理，撰写实验说明 | 本方向 `_env/`、本题代码与 `README.md`、`results/executor-XX/` 原始输出及 `EXECUTED`（或 `IMPLEMENTED`）事件 | 代码以清晰展示技术机制为先；预期落空须如实记录并补充诊断；严禁伪造输出、覆写旧批次、自审或签收 |
| **Auditor（独立审核员）**<br>[lab-auditor](../.agents/skills/lab-auditor/SKILL.md) | 全新独立子会话接手 `EXECUTED` 版本；**动静合一**检查控制变量、代码可读性与原理边界，并亲自从空环境复跑核对结果与清理情况 | 仅限本题 `results/auditor-XX/` 复跑原始日志、`results/audit-XX.md` 独立审核报告及 `AUDITED` / `FAILED` / `BLOCKED` 事件 | 操作者标识必须区别于 `owner`、`executor` 与 `coordinator`；禁止复制作者日志充当复跑，禁止直接代改受审实现代码 |

## 角色实例化说明

- **按需激活而非预设固定编制**：不再预设八个常驻 Owner 岗位。无论用户选择路线表已有的产品（如 `MySQL`、`RabbitMQ`、`Kubernetes`），还是新增任意后端技术（如 `Netty`、`Elasticsearch`），均通过加载同一个 [lab-topic-owner](../.agents/skills/lab-topic-owner/SKILL.md) 规程按具体产品目录 `labs/<产品>/` 实例化。
- **跨产品综合场景**：当验证缓存一致性、分布式事务或秒杀链路等多组件课题时，以 `scenarios/<场景名>/` 替代 `labs/<产品>/` 作为可写边界，协同流程完全一致。
