# MySQL 03 · 选择性与索引选择 · 运行前设计

订单大量积压后，同一条读取待处理订单的 SQL 会选择哪条访问路径？[01 的次列对照](../01-composite-index/results/acceptance.md)更换谓词时也改变了命中比例。本题固定 SQL、投影、索引定义和总行数，改变待处理订单的占比，观察 MySQL 对二级索引查找和全表扫描的选择。

## 假设与证伪

低命中时，预期优化器用二级索引定位少量订单，再通过主键取得索引外的 `payload`。高命中时，预期读取聚簇记录的估算成本上升，优化器可能选择扫描全表后过滤。预注册的方向性假设为 **0.1% 档选择非覆盖二级索引访问，99.9% 档选择全表扫描**。中间六档用于观察路径变化，具体位置待测。证据来自传统计划和执行树，成本值按优化器估算记录。 [InnoDB 聚簇与二级索引](https://dev.mysql.com/doc/refman/8.4/en/innodb-index-types.html) · [MySQL 8.4 成本模型](https://dev.mysql.com/doc/refman/8.4/en/cost-model.html)

只在相邻采样点路径不同时记录变化区间。如果多个区间发生变化，逐个报告。在八档均选择同一路径时，记录这八档均未观察到切换。端点不符合假设时，保留完整证据并标记相应预期落空。

## 固定输入与变化项

目标版本为 MySQL 8.4.13 固定镜像，沿用 `lab-mysql`、`127.0.0.1:13306`、1 CPU、1280 MiB 容器内存、640 MiB 数据目录 tmpfs 和 64 MiB InnoDB 缓冲池。运行使用容器内 root socket。仅使用 `lab_mysql_03`，串行重建一张 `orders` 表，实际版本、镜像摘要、架构及会话设置由执行者记录。[共享编排](../_env/compose.yaml)

`orders` 用 InnoDB，列为 `id INT UNSIGNED NOT NULL`、`order_state TINYINT UNSIGNED NOT NULL`、`payload VARCHAR(256) CHARACTER SET ascii COLLATE ascii_bin NOT NULL`。主键是 `id`，唯一的二级索引定义为 `KEY idx_order_state (order_state)`。各档采用相同 DDL、按主键升序装入、相同统计策略（`STATS_PERSISTENT=1`、`STATS_AUTO_RECALC=0`，沿用默认采样页数），装载完成后执行一次 `ANALYZE TABLE`。每档以相同顺序采集，不创建直方图、不使用索引提示。统计采样值、物理页布局和缓存状态仍可能变化。 [InnoDB 持久统计与采样](https://dev.mysql.com/doc/refman/8.4/en/innodb-persistent-stats.html)

主键固定为 1 至 100,000。每行 `payload` 为 `order-` 加六位十进制主键，再用 ASCII `x` 右侧填充至 256 字节。令 `n = id - 1`，当 `MOD(7919 * n + 17, 100000) < K` 时 `order_state = 1`，其余为 `0`。7919 与 100,000 互质，余数遍历一个完整排列，因此每档恰有 `K` 行命中。该式让命中主键分散在表中，且较高档包含较低档全部命中行。

| 命中比例 | 0.1% | 1% | 5% | 10% | 20% | 40% | 80% | 99.9% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `K` | 100 | 1,000 | 5,000 | 10,000 | 20,000 | 40,000 | 80,000 | 99,900 |

受测 SQL 在每档都相同。它读取索引外的 `payload`，且无排序、分页或聚合。

```sql
SELECT id, payload FROM lab_mysql_03.orders WHERE order_state = 1;
```

## 采样与交接判据

1. **环境**。记录 Docker 和 Compose 版本、实例 UUID、MySQL 小版本、架构、镜像摘要、`optimizer_switch`、`eq_range_index_dive_limit`、InnoDB 统计采样页数。启动前检查端口、宿主机可用内存和 Compose 项目资源。当前资源预算为每轮一套共享实例，作者与验证者各预计使用 30 分钟，由 Director 分别排期。
2. **每档输入**。保存建表定义、索引、`ANALYZE TABLE` 输出及该表在 `mysql.innodb_table_stats` 和 `mysql.innodb_index_stats` 的统计。核对总行数为 100,000，两种状态各为 `K`、`100000 - K`，并确认全表 payload 长度均为 256 字节。
3. **每档计划**。按 `ANALYZE TABLE` → 输入核对与统计 → `EXPLAIN FORMAT=TRADITIONAL` → `EXPLAIN ANALYZE FORMAT=TREE` → 原 SQL 的顺序执行。同档计划与查询使用相同会话设置。保存实际 SQL、传统计划和完整执行树，分别记录访问节点和过滤节点的估算行数、实际行数与 `loops`。以执行树的访问节点判定索引查找或表扫描，如出现其他路径，按原样记录。如果两份计划显示不同路径，分别记录并追查。全表扫描时预计读取 100,000 行再过滤至 `K`，其他路径以实际访问节点为准。[EXPLAIN 输出字段](https://dev.mysql.com/doc/refman/8.4/en/explain-output.html) · [EXPLAIN ANALYZE 迭代器统计](https://dev.mysql.com/doc/refman/8.4/en/explain.html#explain-analyze)
4. **每档结果**。从原 SQL 输出统计行数，并在客户端按 `id` 数值升序规范化为无表头的 `id<TAB>payload<LF>`，用 SHA-256 与从种子公式独立生成的预期字节流比较。逐档保留行数、双方摘要及比较结果，执行树根节点的实际输出也须和 `K` 一致。大量明细可在本地临时处理，结果目录保存精简证据。采集错误、命中数或摘要不符需要留痕排查。
5. **两轮与独立复跑**。执行者交付 `make up/seed/run/reset/down`。`seed` 初始化本题库与固定主键输入，`run` 从 0.1% 档开始逐档重建并采样，`reset` 只移除 `lab_mysql_03`。空实例首跑后确认复位使该库消失、实例 UUID 保持一致，再 `seed` 和 `run`。验证者在独立工作树和空项目环境使用相同实现复跑，并以不同 UUID 证明新实例。各批保留命令、输出、退出状态及 `down` 后项目容器、网络、卷为空的检查。

命中行、投影摘要和根节点实际行数须跨轮一致。估算行数和采样统计允许漂移。若某档计划跨轮变化，或端点预期落空，保留冲突结果及该档统计，另行采集优化器跟踪作为诊断。相邻两档各自跨轮稳定且路径互异时，可报告可复现的变化区间。波动档单列。如果输入、计划或清理证据缺失，按方向流程记录失败及重跑条件。[MySQL 8.4 优化器跟踪](https://dev.mysql.com/doc/refman/8.4/en/optimizer-tracing.html)

## 工程边界

本题将结果用于排查订单分布变化后的计划漂移。实际生产排查可先比对两次慢查的谓词、投影和估算误差，再用真实分布重放。这里的行数是执行树节点输出，单次执行时间和估算成本无法推出磁盘 I/O 次数或线上延迟。结论限于本题的版本、行宽、离散分布和固定采样顺序。覆盖索引、主键聚集分布、冷热缓存和其他版本会影响路径选择，需要各自的对照。
