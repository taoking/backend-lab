# 任务看板

统筹者维护已开工方向入口、当前活跃分支和跨方向重型资源占用。单题进度统一由各方向 `plan.md` 的事件表派生，运行 `python3 scripts/lab.py` 查看实时汇总。

| 已开工方向 | 端口段 | 入口与进度 |
| --- | --- | --- |
| MySQL | 13300–13399 | [研究路线](labs/mysql/README.md) · [任务计划](labs/mysql/plan.md) · [面试索引](labs/mysql/interview.md) |
| Redis | 13400–13499 | [研究路线](labs/redis/README.md) · [任务计划](labs/redis/plan.md) · [面试索引](labs/redis/interview.md) |
| Java | 13500–13599 | [研究路线](labs/java/README.md) · [任务计划](labs/java/plan.md) · [面试索引](labs/java/interview.md) |
| RabbitMQ | 13600–13699 | [研究路线](labs/rabbitmq/README.md) · [任务计划](labs/rabbitmq/plan.md) · [面试索引](labs/rabbitmq/interview.md) |

## 当前活跃分支与资源状态

- **RabbitMQ 分支 `lab/rabbitmq-01-queue-types`**：队列类型对照，使用单节点 Compose 项目 `lab-rabbitmq`。
- **重型环境占用**：当前空闲（无活跃容器或集群占用）。
- **治理分支 `lab/governance-03-role-prompts`**：收敛为“用户拍板选题 + 四角色分工（统筹者 / 技术实验负责人 / 实施者 / 独立审核员）”与单题单分支模型，落地 `.agents/skills/` 可执行规程并升级 `scripts/lab.py`。详见[演进记录](history.md#2026-12-01--四角色协同精简与可执行提示词skills落地)。
