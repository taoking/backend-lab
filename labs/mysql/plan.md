# MySQL 任务计划

当前任务为 **01 复合索引与执行计划**。实验入口见 [01 README](01-composite-index/README.md)。路线与选题见[方向首页](README.md)，待验证的问题见[面试索引](interview.md)。

## 实施与验收

- 在 `_env/` 固定 MySQL 镜像版本，配置就绪检查，使用项目名 `lab-mysql` 和本方向登记的端口段。
- 为实验使用独立数据库和可重复生成的数据，记录索引定义、数据量和分布。提供实验目录内的 `make up/seed/run/reset/down` 五个目标，复位范围限于本实验的数据库。
- 对照一：固定数据和返回列，仅改变查询条件，分别测试复合索引的首列、非首列和两列。
- 对照二：固定查询条件，仅改变返回列，对照覆盖投影与需要读取索引外列的投影。
- 在 `results/` 保存代表性 SQL 与完整文本执行计划。比较访问路径、估算与实际行数，区分扫描节点和过滤节点。解释观察到的差异。
- 在新环境、保留容器但复位实验数据的环境各跑一次，核对初始行数和查询结果，验证清理。更新实验状态，给面试要点附证据并同步方向索引。

下一步由 Director 核对[技术审查](01-composite-index/results/review-01.md)与[独立复跑](01-composite-index/results/verifier-01/verification.md)并签收。实现及证据从[运行前设计](01-composite-index/design.md)追踪。

## 待协调

暂无。需要修改公共文件或调整端口时在此记录。

## 实验事件

```lab-events
01-composite-index | PROPOSED | owner | coordinator | README.md
02-index-conversion | PROPOSED | owner | coordinator | README.md
03-selectivity | PROPOSED | owner | coordinator | README.md
04-mvcc | PROPOSED | owner | coordinator | README.md
05-locks | PROPOSED | owner | coordinator | README.md
01-composite-index | DESIGNED | owner | coordinator | 01-composite-index/design.md
01-composite-index | IMPLEMENTED | executor | executor-session | 01-composite-index/Makefile,01-composite-index/seed.sql,01-composite-index/queries.sh,_env/compose.yaml,01-composite-index/README.md
01-composite-index | FAILED | executor | executor-session | 01-composite-index/results/executor-01/environment.txt,01-composite-index/results/executor-01/diagnosis.txt
01-composite-index | IMPLEMENTED | executor | executor-session | _env/compose.yaml,01-composite-index/Makefile,01-composite-index/queries.sh
01-composite-index | EXECUTED | executor | executor-session | 01-composite-index/results/executor-02/fresh.txt,01-composite-index/results/executor-02/after-reset.txt,01-composite-index/results/executor-02/environment.txt,01-composite-index/results/executor-02/cleanup.txt,01-composite-index/README.md
01-composite-index | REVIEWED | reviewer | review-session | 01-composite-index/results/review-01.md
01-composite-index | VERIFIED | verifier | verify-session | 01-composite-index/results/verifier-01/verification.md,01-composite-index/results/verifier-01/replay.txt
```
