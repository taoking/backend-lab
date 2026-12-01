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
