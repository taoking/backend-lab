# MySQL 01 · 复合索引与执行计划

订单列表在改动筛选条件或返回字段后会读多少行？先看[预注册设计](design.md)，再对照各节点的执行计划。实验采用固定的数据生成公式，适合练习生产慢查询的定位步骤。

## 环境和输入

需要 Docker Compose v2 或更新版本、Make、Bash；镜像固定为 MySQL 8.4.13 的摘要，[共享编排](../_env/compose.yaml)限定 1 CPU、1280 MiB 内存，绑定 127.0.0.1:13306。客户端在容器内使用本地 root socket，无需外部凭据。MySQL 数据临时保存在 640 MiB tmpfs 中。仅在 MySQL 方向独占窗口运行，down 会释放此临时实例的全部数据。保留实例时使用 reset，它只删除 lab_mysql_01。

[seed.sql](seed.sql)生成 n=0…9999 的 10,000 笔订单，主键为 n+1，租户为 n mod 1000，状态为 floor(n/1000) mod 5，每个租户与状态组合命中两行。payload 长 96 个 ASCII 字节。主键之外只有 (tenant_id, order_state) 索引。每轮先 ANALYZE TABLE，四个查询在同一客户端会话、同一统计环境下执行，不加提示或强制索引。

## 预期与判据

[queries.sh](queries.sh)的 A、B、C 保持投影一致，分别按首列、次列、两列匹配，命中数应为 10、2000、2。预计 A/C 能用索引定位；B 可能扫描整棵二级索引，具体以访问节点的 actual rows 与过滤后行数区分，也记录其他可能的访问方式。D 在 C 的基础上只加 payload，预期两条主键相同而覆盖标记消失。若优化器改选其他路径，记录证据并解释。每轮保留传统计划、完整执行树、输出行数、主键和与输出投影的 CRC 汇总；CRC 仅作为复跑指纹。估算值、耗时和新实例的 UUID 可变。

## 命令

在本目录依序执行。运行前用 `docker ps -a --filter label=com.docker.compose.project=lab-mysql` 核对环境独占；新实例应没有同项目容器。每次独立采样使用新的日志文件，避免覆盖历史。

```sh
make up
make seed
make run
make reset
make seed
make run
make down
docker ps -a --filter label=com.docker.compose.project=lab-mysql
```

## 真实结果和原理分析

实际运行后附每组读数、预期差异及清理证据。
