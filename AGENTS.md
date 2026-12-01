# 协作约定

- 使用中文回答，实验文档用中文编写，测试代码优先保证清晰易读、便于工程师动手修改验证。
- 修改代码前，先阅读根目录的 README.md、plan.md 和 AGENTS.md，再查看对应方向及实验的说明。
- 长任务维护对应方向的 `plan.md`；根 `plan.md` 只维护各方向入口、活跃分支与跨方向重型资源状态，不记录分钟级会话流水账。
- 不确定时先说明风险和待验证项。预期现象与真实运行结果分开记录，保留实际输出；未实跑实验不得标为完成。
- 每次提交前列出本次实际执行的测试或检查命令及其结果。

## 目录、分支与资源边界

每个方向（或综合场景）同一时间最多由一位写者操作，根目录公共文件由统筹者维护。

- **阅读顺序**：接手方向任务时，先读根目录 AGENTS.md、README.md、plan.md，再读方向 README.md、plan.md 及可选的方向 AGENTS.md，最后读本次实验 `design.md` 与 README。
- **改动范围**：实施与审核角色只修改目标 `labs/<产品>/`（或 `scenarios/<场景名>/`）内的文件。根目录 README.md、plan.md、AGENTS.md、history.md、`governance/`、`scripts/` 和 `templates/` 由统筹者统一更新。
- **单题单分支**：每个实验使用一条任务分支 `lab/<产品>-<序号>-<英文短名>`（如 `lab/rabbitmq-01-queue-types`），在同一分支内串行完成设计、实施和独立审核，不为单题内部阶段拆分子分支或多套 worktree；仅在跨不同产品方向并行推进时使用方向级 git worktree 隔离。
- **端口与容器**：宿主机端口只使用本方向在根 README 登记的端口段；Compose 文件固定声明 `name: lab-<产品>`（综合场景为 `lab-scenario-<场景名>`）。只启停本方向的 compose 项目，严禁执行 `docker system prune`、`docker volume prune` 等全局清理命令。
- **重型资源**：同一宿主机同时只运行一套重型环境（如 StarRocks、Doris、Kafka 集群或 Kubernetes 集群），在根看板登记占用并在实验 `down` 后释放。

## 四角色协同与可执行提示词

仓库采用**“用户拍板选题 + 四角色分工制衡”**机制（完整权限与门禁见 [角色矩阵](governance/roles.md) 与 [实验流转](governance/workflow.md)）。各角色在执行对应阶段前必须加载其标准规程（Workspace Skills）：

1. **统筹者（Coordinator）** · [规程](.agents/skills/lab-coordinator/SKILL.md)：驻守主会话，负责全局路线、端口与分支登记、串行调度独立子会话，以及按质量门禁与材料指纹签署最终验收（`ACCEPTED`）。
2. **技术实验负责人（Topic Owner）** · [规程](.agents/skills/lab-topic-owner/SKILL.md)：当用户新选技术方向（如 RabbitMQ）或规划下一题时在主会话激活，评估候选题目并向用户提交《立项确认单》（验证题目、客户端语言栈、最小对照变量），**必须经用户明确确认后**才落盘 `design.md` 并登记 `CONFIRMED`。
3. **实验实施者（Executor）** · [规程](.agents/skills/lab-executor/SKILL.md)：由独立子会话担任，按已确认的设计实现简洁易读的测试代码与五步入口（`up / seed / run / reset / down`），真实完成空实例首跑、复位重跑与清理取证，登记 `EXECUTED`。
4. **独立审核员（Auditor）** · [规程](.agents/skills/lab-auditor/SKILL.md)：由与设计、实施、统筹均不重叠的全新独立子会话担任，**动静合一**完成静态代码/原理审查与干净环境独立复跑，出具审核报告并登记 `AUDITED`（阻断问题记 `FAILED` 退回）。禁止同一会话换称谓自我审查或自我签收。
