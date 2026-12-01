# MySQL 02 · 隐式类型转换与索引访问 · 运行前设计

订单号列有索引，比较值漏写引号后，两条查询返回同一条订单时，读取路径会怎样变化？用户确认用 SQL、`mysql` CLI 和 Shell/Make，固定数据、索引与查询投影，仅切换 `VARCHAR` 列右侧比较字面量的类型。

## 固定环境与数据

- 复用[共享编排](../_env/compose.yaml)中固定摘要的 MySQL 8.4.13 镜像。项目为 `lab-mysql`，绑定 `127.0.0.1:13306`，沿用 1 CPU、1280 MiB 容器内存、640 MiB 数据目录 tmpfs 和 64 MiB InnoDB 缓冲池。客户端通过容器内 Unix socket 执行。
- 仅使用 `lab_mysql_02.orders`，InnoDB。列为 `id INT UNSIGNED NOT NULL PRIMARY KEY`、`order_no VARCHAR(16) CHARACTER SET ascii COLLATE ascii_bin NOT NULL`、`payload VARCHAR(100) CHARACTER SET ascii COLLATE ascii_bin NOT NULL`，二级索引为 `KEY idx_order_no (order_no)`，无其他索引。
- 按主键升序装入 `1` 至 `10000`，每个订单号为对应主键的标准十进制字符串。`payload` 为 `order-` 加主键，右侧以 `x` 补至 96 字节。装载后执行一次 `ANALYZE TABLE`。两组使用同一张表、相同统计与会话设置，无索引提示。投影固定为 `id, order_no`。

## 对照与预期

| 组别 | SQL | 预期访问路径 | 预期结果 |
| --- | --- | --- | --- |
| 字符串 | `SELECT id, order_no FROM orders WHERE order_no = '4200'` | 通过 `idx_order_no` 做覆盖索引等值查找，直接输出 1 行。 | 同一行 `(4200, '4200')` |
| 整数 | `SELECT id, order_no FROM orders WHERE order_no = 4200` | 字符串列参与数值比较，预计无法按订单号做等值查找。可能全扫描二级索引或扫描表，再过滤至 1 行。 | 同一行 `(4200, '4200')` |

标准十进制输入确保两组命中同一行，因此可以单独比较访问路径。整数比较的一般语义允许多个不同的字符串对应同一个数值。若观察到整数比较使用 `idx_order_no` 全索引扫描，记录索引名、扫描节点和过滤节点。若使用等值或范围查找，按实际计划记录，并检查 MySQL 版本、输入和优化器设置。[MySQL 类型转换](https://dev.mysql.com/doc/refman/8.4/en/type-conversion.html)

两组在同一客户端会话依次执行，保留实际 SQL、`EXPLAIN FORMAT=TRADITIONAL`、`EXPLAIN ANALYZE FORMAT=TREE` 和原查询结果。在两个 `EXPLAIN` 和原查询后分别紧接 `SHOW WARNINGS`，空结果也如实记录。对照传统计划中的访问类型、候选/实际索引和 `Extra`，再用执行树区分查找、全索引扫描、全表扫描，比较访问和过滤节点各自的估算行数、实际输出及循环次数。告警仅作辅助证据，空告警不决定是否发生转换。[MySQL EXPLAIN](https://dev.mysql.com/doc/refman/8.4/en/explain.html)

## 复跑与适用范围

交付 `make up / seed / run / reset / down`。保存服务端版本、镜像摘要、容器 ID、实例 UUID、SQL 模式、连接字符集与排序规则、`optimizer_switch`、表定义与索引。核对总行数为 10000、不同订单号为 10000、主键范围为 1 至 10000、订单号与主键的标准十进制文本逐行对应及有效载荷总长为 960000 字节。

空实例首跑前确认实验库不存在。`reset` 仅移除 `lab_mysql_02`，确认库数量为零、UUID 不变后重新建库复跑。独立审核从另一个空容器及新 UUID 完成相同两轮。比较输入、原查询结果与访问路径，耗时、连接号及估算值允许变化。若结果不一致、访问路径漂移或证据缺失，保留原始输出并说明原因。`down` 后核对项目容器、网络、卷及端口已释放。

本题覆盖 MySQL 8.4.13 单表、固定查询投影、纯数字字符串和两种字面量。实测的执行树行数用于说明访问差异。函数、字符集转换、前导通配符、预处理参数绑定、非标准订单号及生产延迟均需各自验证。
