# 后端技术实验室

按技术方向学习后端系统。每个实验围绕一个可以动手验证的问题，提供环境配置、测试代码、运行命令、预期现象、真实运行结果和原理分析。

**当前进度：仓库骨架，已实跑实验 0 个。** 从 [MySQL 学习路线](labs/mysql/README.md) 开始，第一题是复合索引如何影响查询的访问路径。

## 如何开始

```sh
git clone https://github.com/taoking/backend-lab.git
cd backend-lab
```

阅读路线和模板只需要 Git 与文本编辑器。后续运行实验时，按该方向与实验的 README 准备环境：同一技术方向可在 `labs/<方向>/_env/` 提供共享基础服务编排（避免重复搭建集群），单实验目录维护专属参数覆盖、初始化数据、测试代码和结果；本地持久化数据统一放入 `.lab-data/`。MySQL 实验计划使用 Docker Compose。

## 学习路线与索引

依次完成一个技术方向，再进入下一个方向。`labs/` 下的一级子目录一律按具体产品扁平化命名（例如后续分别建立 `labs/rabbitmq/`、`labs/kafka/`、`labs/starrocks/`、`labs/doris/`，不额外嵌套分类层级），保留各自的配置和观测结果。

| 顺序 | 技术方向 | 实验主题 | 入口或进度 |
| --- | --- | --- | --- |
| 1 | MySQL | 复合索引、索引失效、执行计划、MVCC、锁竞争 | [五个实验的学习顺序](labs/mysql/README.md) |
| 2 | Redis | 内存淘汰、大 Key、热 Key、集群故障 | 待开始 |
| 3 | Java | 线程池、虚拟线程、JVM 与 GC | 待开始 |
| 4 | Spring Cloud | 服务雪崩、熔断、限流、链路追踪 | 待开始 |
| 5 | RabbitMQ / Kafka | 消息丢失、重复消费、积压、吞吐量 | 待开始 |
| 6 | StarRocks / Doris | 查询性能、物化视图、数据建模 | 待开始 |
| 7 | PHP | Laravel 队列、Hyperf 协程、PHP 8.x | 待开始 |
| 8 | Kubernetes | 服务故障、资源限制、扩缩容 | 待开始 |

## 如何新增一个实验

1. 在 [任务计划](plan.md) 写下本次要回答的问题和验收条件。按具体产品与两位序号建目录，例如 `labs/mysql/01-composite-index/`；若同方向多个实验共用基础容器或集群，将通用编排放在 `labs/<产品>/_env/`。
2. 将[实验模板](templates/experiment/README.md)复制为实验目录的 README。按需添加增量配置、初始化数据、测试代码和复位脚本。
3. 先写预期，再运行基线和对照测试。把精简可公开的关键文本输出或轻量图表存入该实验的 `results/`（`.hprof`、`.jfr` 等重型二进制产物不入库），在 README 中引用并解释差异。
4. 从干净环境复跑并验证清理步骤。在技术方向页添加实验链接，同步首页与任务计划。状态依次为**待开始、进行中、已实跑**。

协作与提交规则见 [AGENTS.md](AGENTS.md)，框架评估与演进记录见 [history.md](history.md)。
