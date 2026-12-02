# 后端技术实验室

按技术方向做可以运行的后端实验，用实测结果理解问题，并整理成面试可用的结论。每个实验围绕一个可以动手验证的问题，提供环境配置、测试代码、运行命令、预期现象、真实运行结果和原理分析。

## 如何开始

```sh
git clone https://github.com/taoking/backend-lab.git
cd backend-lab
```

阅读路线和模板只需要 Git 与文本编辑器。运行实验时，按对应方向与实验的 README 准备环境，建议从 [MySQL](labs/mysql/README.md) 开始。

## 方向索引

| 方向 | 实验主题 | 端口段 | 入口 |
| --- | --- | --- | --- |
| MySQL | 复合索引、索引失效、执行计划、MVCC、锁竞争 | 13300–13399 | [路线](labs/mysql/README.md) · [面试题](labs/mysql/interview.md) |
| Redis | 值大小与延迟、热键、内存淘汰、复制与故障切换 | 13400–13499 | [路线](labs/redis/README.md) · [面试题](labs/redis/interview.md) |
| Java | 线程池、虚拟线程、GC、堆内存诊断 | 13500–13599 | [路线](labs/java/README.md) · [面试题](labs/java/interview.md) |
| RabbitMQ | 队列类型、发布确认与路由、重投与死信、预取与积压 | 13600–13699 | [路线](labs/rabbitmq/README.md) · [面试题](labs/rabbitmq/interview.md) |

调度与资源见[任务看板](plan.md)，全部实验进度用 `python3 scripts/lab.py` 查看（Python 3.9+、Git）。以下方向按需启用，开工时按[新增方向](#新增方向)登记。

- Spring Cloud：服务雪崩、熔断、限流、链路追踪
- Kafka：消息丢失、重复消费、积压、吞吐量
- StarRocks、Doris：查询性能、物化视图、数据建模
- PHP：Laravel 队列、Hyperf 协程、PHP 8.x
- Linux、Docker、Kubernetes 与可观测性：服务故障、资源限制、扩缩容与诊断

列表只是示例，可以随时增加其他方向。

## 目录约定

```
labs/<方向>/                  一个具体产品一个目录，如 rabbitmq、kafka 分开建
├── README.md                 知识地图、路线和实验索引
├── plan.md                   本方向任务进度
├── interview.md              面试题与实验证据的对照
├── AGENTS.md                 可选，本方向专属约定
├── _env/                     本方向共享的基础服务编排
└── <两位序号>-<英文短名>/      单个实验
    ├── README.md
    ├── Makefile 或 run.sh    统一入口：up / seed / run / reset / down
    ├── 测试代码、初始化数据、参数覆盖
    └── results/              精简的文本输出与轻量图表
scenarios/<场景名>/            跨多个方向的综合实验，如缓存一致性、秒杀
```

- 只为已开工的方向、实验和场景建目录，不提前建空目录。
- 本地持久化数据统一放在 `.lab-data/`，不入库。
- 综合场景的结构与方向相同，环境写在场景目录内，可以引用相关方向的 `_env/`。

## 新增方向

1. 用户选定某项技术后，主会话激活[技术实验负责人规程](.agents/skills/lab-topic-owner/SKILL.md)，参考[选题地图](governance/research.md)拆解 3～5 个候选实验，**与用户确认本次验证哪些题目、先后顺序及客户端技术栈**。
2. 由[统筹者](.agents/skills/lab-coordinator/SKILL.md)在方向索引登记端口段（每个具体产品分配 100 个未占用端口），并在[任务看板](plan.md)追加入口。
3. 将[方向模板](templates/direction/README.md)复制为 `labs/<方向>/README.md`，复制[方向计划模板](templates/direction/plan.md)，登记已确认的候选提案（`PROPOSED`），日常进度直接维护在方向目录。

## 新增实验

1. **选题确认（`CONFIRMED`）**：技术负责人按用户确认的范围与对照方案落盘 `design.md`（写明假设、固定/改变变量与预期判据），切出单题分支 `lab/<产品>-<序号>-<英文短名>`。
2. **独立实施（`EXECUTED`）**：派发独立的[实验实施者](.agents/skills/lab-executor/SKILL.md)子会话，将[实验模板](templates/experiment/README.md)复制为实验 README，实现直观易读的测试代码与五步入口（`up / seed / run / reset / down`），真实运行基线组和对照组，将原始输出存入 `results/executor-XX/`。
3. **独立审核（`AUDITED`）**：派发全新的[独立审核员](.agents/skills/lab-auditor/SKILL.md)子会话，动静合一审查代码控制变量与原理解析，并亲自从干净环境复跑留存 `results/auditor-XX/` 日志与 `results/audit-XX.md` 报告。
4. **统筹验收（`ACCEPTED`）**：统筹者核验质量门禁与材料指纹，写入 `results/acceptance.md` 签收后合并回 `main`，同步方向与面试索引并向用户复盘关键结论。

## 治理入口

- [角色与权限矩阵](governance/roles.md)及四套可执行规程（[统筹者](.agents/skills/lab-coordinator/SKILL.md) · [技术负责人](.agents/skills/lab-topic-owner/SKILL.md) · [实施者](.agents/skills/lab-executor/SKILL.md) · [独立审核员](.agents/skills/lab-auditor/SKILL.md)）明确各阶段如何协同。
- [专题知识地图与候选选题库](governance/research.md)提供各方向的选题启发参考。
- [实验流转与验收门禁](governance/workflow.md)规定五步标准生命周期（`PROPOSED → CONFIRMED → EXECUTED → AUDITED → ACCEPTED`）及退回机制。
- [基线审计](governance/audit.md)、[试点验收书](labs/mysql/01-composite-index/results/acceptance.md)与[演进记录](history.md)保留历次治理决策与实测依据。

## 新增综合场景

首次开展跨产品实验时，由协调者在根看板登记场景、分支和独立端口段，将入口加入首页。负责人在 `scenarios/<场景名>/` 维护路线、计划和面试索引，按实验模板组织测试。引用产品编排时使用场景自己的项目名、端口和数据目录，确保场景可以独立清理。

协作与提交规则见 [AGENTS.md](AGENTS.md)，结构决策见[演进记录](history.md)。
