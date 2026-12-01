# MySQL 02 · 隐式类型转换与索引访问

有索引的字符串订单号与字符串或整数比较，返回同一条订单时，MySQL 会通过什么路径读取？[运行前设计](design.md)固定查询和输入，仅改变谓词右侧字面量的类型。

## 环境配置

使用 Docker Compose、Make 与镜像自带的 `mysql` CLI。[共享编排](../_env/compose.yaml)锁定 MySQL 8.4.13 镜像摘要，设定 1 CPU、1280 MiB 容器内存、640 MiB 数据目录 tmpfs 与 64 MiB InnoDB 缓冲池。Compose 项目为 `lab-mysql`，宿主机地址为 `127.0.0.1:13306`。`make up` 等待健康检查，再经容器内 Unix socket 查询实际服务端版本、实例 UUID 和实验库数量。

## 测试代码

[种子 SQL](seed.sql)在 `lab_mysql_02.orders` 中依主键升序生成 10,000 行。订单号是主键对应的十进制字符串，`payload` 固定 96 字节。除了主键，只建 `idx_order_no (order_no)`。种子生成后执行一次 `ANALYZE TABLE`。

[采样 SQL](queries.sql)用同一连接记录会话配置、表结构、索引及数据规模，随后依次运行字符串和整数两组。每组采集传统 `EXPLAIN`、`EXPLAIN ANALYZE FORMAT=TREE` 与实际查询结果，各自紧接 `SHOW WARNINGS`。数据校验中的 `noncanonical_order_numbers` 比较订单号的十六进制表示，按字节核对标准十进制文本。

## 运行命令

从本目录执行，运行前确认 `lab-mysql` 项目和 `13306` 端口独占。空实例首跑的实验库数量应为 `0`。复位只移除 `lab_mysql_02`，检查复位后实验库数量为 `0` 且 UUID 不变。发生异常时先保存原始输出，再执行 `make down` 释放本次项目资源。

```sh
docker compose -p lab-mysql -f ../_env/compose.yaml ps -a
make up
make seed
make run
make reset
make seed
make run
make down
```

## 预期现象

| 比较条件 | 预期访问路径 | 预期结果 |
| --- | --- | --- |
| `order_no = '4200'` | 覆盖索引等值查找 | 一行 `(4200, '4200')` |
| `order_no = 4200` | 可能进行全索引扫描或全表扫描，再按数值比较过滤 | 一行 `(4200, '4200')` |

同时检查传统计划中的 `type`、`key`、`Extra`，以及执行树中访问与过滤节点的行数。告警和实际查询输出都保留。输入仅包含标准十进制字符串，因此在本实验里两组返回相同的一行。[MySQL 类型转换](https://dev.mysql.com/doc/refman/8.4/en/type-conversion.html)

## 真实运行结果

2026-12-01（新加坡时间），`mysql-02-executor` 在实现提交 `bf4e7a4` 上执行。实测 MySQL 8.4.13 / aarch64，Docker 29.4.2、Compose v5.1.3，服务端 UUID 为 `23100b1e-ed74-11f1-9a70-d2fafc07c57c`。实验库在首跑前和复位后均为零，复位前后 UUID 一致。两轮数据校验均为 10,000 行、10,000 个不同订单号、主键范围 1 至 10,000、零个非标准订单号及 960,000 字节 `payload`。[运行环境](results/executor-01/environment.txt) · [首跑](results/executor-01/fresh.txt) · [复位重跑](results/executor-01/after-reset.txt)

| 比较条件 | 两轮的传统计划 | 两轮的执行树节点 | 两轮的实际结果 |
| --- | --- | --- | --- |
| `order_no = '4200'` | `type=ref`，`key=idx_order_no`，`Using index` | 覆盖索引查找，估算 1 行，实际输出 1 行 | 一行 `(4200, '4200')` |
| `order_no = 4200` | `type=index`，`key=idx_order_no`，`Using where; Using index` | 覆盖索引扫描估算 10,051 行，实际输出 10,000 行。上层过滤估算 1,005 行，实际输出 1 行 | 一行 `(4200, '4200')` |

两组执行树的所有节点均运行一次。整数比较的两种 `EXPLAIN` 都分别为 `ref` 和 `range` 访问给出 `1739`，提示 `order_no` 上的类型或排序规则转换。两组的传统计划后都出现 `1003` 查询说明，两组普通 `SELECT` 的 `SHOW WARNINGS` 均为空。[字符串首跑计划](results/executor-01/fresh.txt#L131) · [整数首跑计划与告警](results/executor-01/fresh.txt#L199) · [复位重跑](results/executor-01/after-reset.txt)

`up → seed → run → reset → seed → run → down` 七次调用均退出 `0`。`down` 后项目容器、网络和卷均为空，`127.0.0.1:13306` 可绑定。日志保留命令、输出和退出码，Docker 进度行的行末空格已去除。[清理记录](results/executor-01/cleanup.txt)

## 原理分析

字符串字面量保留字符串等值比较，`idx_order_no` 可直接定位订单号 `'4200'`。整数比较将列值带入数值比较，而不同字符串可能转换成相同数值。在本组数据上两条查询返回相同记录，优化器依然选择扫描整个二级索引再过滤整数谓词。这个路径从执行树的扫描节点、过滤节点和实际行数得到验证。[首跑](results/executor-01/fresh.txt) · [MySQL 类型转换](https://dev.mysql.com/doc/refman/8.4/en/type-conversion.html)

两个执行计划都显示 `idx_order_no` 和 `Using index`。InnoDB 二级索引记录包含索引列和主键，所以查询只投影 `order_no` 与 `id` 时可由这个索引提供数据。`Using index` 描述投影覆盖情况，`type` 和执行树进一步说明读取方式。整数对照中的 `type=index` 及 10,000 行扫描输出表明索引树被完整遍历。[整数首跑](results/executor-01/fresh.txt#L199) · [MySQL 执行计划字段](https://dev.mysql.com/doc/refman/8.4/en/explain-output.html) · [InnoDB 二级索引结构](https://dev.mysql.com/doc/refman/8.4/en/innodb-index-types.html)

结论适用于本版本、标准十进制订单号、固定投影和本组数据分布。业务排查时可先核对实际 SQL 的比较值类型，再检查访问节点和行数。实际驱动的预处理参数绑定、其他字符或排序规则、函数与前导通配符需要单独实测。实验中的行数是迭代器输出，单次执行时间也受缓存等条件影响，生产延迟与物理 I/O 需另测。[适用范围](design.md#复跑与适用范围)

## 面试要点

- **返回同一行，读取工作量会一样吗？** 这两条查询最终都返回订单 4200。字符串比较做等值定位，整数比较的扫描节点交出 10,000 行，上层过滤才留下 1 行。[首跑执行树](results/executor-01/fresh.txt)
- **`key=idx_order_no` 和 `Using index` 能说明访问路径吗？** 两组都有这两项。传统计划的 `ref` 和 `index` 类型，加上执行树里的查找与扫描节点，能区分具体路径。[复位重跑](results/executor-01/after-reset.txt)
- **普通 `SELECT` 没有告警，如何取证？** 记录原查询后的告警，同时看 `EXPLAIN` 后的 `SHOW WARNINGS`。本题普通查询后均为空，整数比较的计划后有 `1739`，指向索引的 `ref` 和 `range` 访问。[整数计划与告警](results/executor-01/fresh.txt#L199)

## 独立交接

实施证据和运行入口已登记在[方向事件](../plan.md)，由独立审核员在空 `lab-mysql` 项目复跑。
