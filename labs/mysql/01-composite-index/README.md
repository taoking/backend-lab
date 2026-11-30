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

2026-12-01（新加坡时间）在实现提交 `70531ce` 上启动空实例，MySQL 8.4.13 / aarch64、Docker 29.4.2、Compose 5.1.3。首次探针曾用 TCP 登录本地 socket 账号，返回错误 1130，执行者中止等待并释放实例；改用最终 mysqld 的 socket 探针后启动成功。[失败诊断](results/executor-01/diagnosis.txt) · [成功环境](results/executor-02/environment.txt)

| 对照 | 优化器访问路径 | 首轮估算行数 → 实际行数（loops 均为 1） |
| --- | --- | --- |
| A · 租户 42 | Covering index lookup，ref，key_len=4 | 查找 10 → 10 |
| B · 状态 3 | Covering index scan，再按状态过滤 | 扫描 10,043 → 10,000；过滤输出 1,004 → 2,000 |
| C · 租户与状态 | Covering index lookup，ref，key_len=5 | 查找 2 → 2 |
| D · C 加 payload | Index lookup，ref，key_len=5 | 查找 2 → 2 |

A 与 C 的键长和常量引用显示优化器分别利用一列和两列定位。B 的次列值分散在不同租户区间中，读取索引叶子 10,000 条后保留 2,000 条。传统计划出现索引名和 Using index，仍须看访问方式与过滤节点才能判定扫描量。C、D 返回相同两笔订单（主键和 11,086），D 的二级索引未包含 payload，需要访问聚簇记录取得它。执行树提供访问方式和行数，无法由此量出磁盘读取次数。[首轮 SQL 与完整计划](results/executor-02/fresh.txt)

复位后 lab_mysql_01 残留数为 0，再次建库仍为同一实例 UUID。两轮的四个输出指纹依次为 3353496636、220098631、2186649309、689514551，输入、行数与访问路径一致。所有正常入口均退出 0。down 后按项目标签查询容器、网络及卷均为空。[复位与重跑](results/executor-02/after-reset.txt) · [环境释放](results/executor-02/cleanup.txt)

## 面试要点与工程迁移

- **如何判断“走了索引”能否减少读取？** 对照 B、C 的 scan / lookup、过滤前后实际行数以及谓词的键列。B 的读放大为 10,000 / 2,000，C 的查找节点直接输出两行。[实际计划](results/executor-02/fresh.txt)
- **为什么加一个返回字段后行数相同却要关注回表？** C 的查询列均可从二级索引取得，D 追加 payload 后覆盖标记消失。排查订单列表时先查实际投影，再评估缩减字段或调整索引；扩大索引还要另测写入成本。[C、D 对照](results/executor-02/fresh.txt)
- **能否推广到所有只查次列的查询？** 当前优化器启用 skip_scan 仍选全索引扫描；分布、选择性、版本或索引变化后需重新采样。本实验为单实例、单会话、等频合成数据，仅测访问计划；并发延迟、冷热缓存差异、其他 MySQL 版本及线上收益尚待验证。[实测变量](results/executor-02/fresh.txt)
