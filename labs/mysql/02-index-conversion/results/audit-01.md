# MySQL 02 独立审核

审核员 `mysql-02-auditor` 于 2026-12-01 审核分支 `lab/mysql-02-index-conversion` 上的提交 `06c3296`。Makefile、种子和采样 SQL 与受测实现 `bf4e7a4` 一致，设计与共享编排与预注册提交 `3f84f49` 一致。[设计](../design.md) · [实施说明](../README.md) · [审核环境](auditor-01/environment.txt)

decision PASS

## 静态审查

| 项目 | 核对结果 |
| --- | --- |
| 固定输入 | 由四位十进制笛卡尔积按主键生成 10,000 行，`order_no` 逐行对应主键的标准十进制文本，负载固定为 96 字节。主键与 `idx_order_no` 是表上的两个索引，种子完成后更新统计信息。[种子](../seed.sql) |
| 对照变量及取证 | 同一 `mysql` 客户端连接依次执行两组，表、投影、会话配置和索引提示条件相同。查询只改变右侧字面量是否带引号。传统计划、执行树和普通查询分别紧接 `SHOW WARNINGS`。[采样 SQL](../queries.sql) |
| 五步入口与隔离 | Compose 复用固定摘要镜像和 `lab-mysql` 项目。启动等待健康检查，再以容器内 Unix socket 查询实际版本和实验库数量。复位只删除 `lab_mysql_02`，关闭操作限于本项目。[运行入口](../Makefile) · [共享编排](../../_env/compose.yaml) |
| 原理与边界 | 字符串等值比较可用 `ref` 定位。整数比较采用数值语义，因此不同文本可能映射为相同数值，实测选择覆盖索引扫描。二级索引包含主键，`id, order_no` 两列可由索引覆盖。计划里的 `Using index` 说明覆盖，查找还是扫描应看 `type` 和执行节点。结论限于 8.4.13、当前投影与数据分布，函数、其他排序规则、前导通配符和驱动参数绑定需各自验证。迭代器输出行数与单次计时不足以判断线上延迟与物理 I/O。[类型转换](https://dev.mysql.com/doc/refman/8.4/en/type-conversion.html) · [传统计划字段](https://dev.mysql.com/doc/refman/8.4/en/explain-output.html) · [InnoDB 二级索引](https://dev.mysql.com/doc/refman/8.4/en/innodb-index-types.html) |

## 独立复跑

审核容器 `92bc2904881f`、服务端 UUID `7cbae3be-ed75-11f1-9120-fa5e003b0571`，实施容器 `40d0afb0dd15`、UUID `23100b1e-ed74-11f1-9a70-d2fafc07c57c`。两批在同一固定摘要镜像上运行 MySQL 8.4.13 / aarch64。执行 `make up → make seed → make run → make reset → make seed → make run → make down`，七次调用均退出 `0`。首跑启动前项目为空，首次启动和复位后实验库数量均为 `0`，复位前后 UUID 一致。[审核环境](auditor-01/environment.txt) · [实施环境](executor-01/environment.txt) · [首跑](auditor-01/fresh.txt) · [复位重跑](auditor-01/after-reset.txt)

审核两轮均验证 10,000 行、10,000 个不同订单号、主键范围 1 至 10,000、零个非标准订单号和 960,000 字节 `payload`。两组均返回一行 `(4200, '4200')`，执行树各节点均为一次循环。[首跑](auditor-01/fresh.txt) · [复位重跑](auditor-01/after-reset.txt)

| 谓词 | 传统计划 | 首跑估算与实测 | 复位后估算与实测 |
| --- | --- | --- | --- |
| `order_no = '4200'` | `ref`，`idx_order_no`，`Using index` | 覆盖索引查找估算 1，实际输出 1 | 覆盖索引查找估算 1，实际输出 1 |
| `order_no = 4200` | `index`，`idx_order_no`，`Using where; Using index` | 覆盖索引扫描估算 9,748，实际输出 10,000。过滤估算 975，实际输出 1 | 覆盖索引扫描估算 10,051，实际输出 10,000。过滤估算 1,005，实际输出 1 |

实施与审核四轮的路径、实际行数、结果和告警一致。整数比较的传统和 TREE 计划各给出两条 `1739`，分别涉及 `ref` 和 `range`。两组传统计划均附带 `1003` 查询说明，直接执行的两个 `SELECT` 后告警均为空。整数计划的估算行数在审核首跑和其余三轮间有差异，实际输出一致，符合预注册允许范围。[四轮核对](auditor-01/verification.txt) · [首跑的整数计划及告警](auditor-01/fresh.txt#L199)

Redis 03 容器事件显示，实施批的 MySQL 容器与这批 Redis 性能采样同机重叠，MySQL 容器运行于新加坡时间 18:44:08 至 18:44:16。独立审核批于 18:53:47 在该 Redis 批次结束后开始取证，复现路径、行数和告警。本题使用这些指标判断查询访问方式，单次计时只作原始记录。重叠证据见提交 `3f8b021` 中的 `labs/redis/03-persistence-cow/results/executor-03/docker-events.txt`。[审核环境](auditor-01/environment.txt)

`down` 后 Compose 项目无容器，项目标签下的容器、网络和卷查询均为空，`127.0.0.1:13306` 可绑定。原始日志保留命令、输出和退出码，行末空白已去除。[清理日志](auditor-01/cleanup.txt)
