# MySQL 学习路线

先通过单会话查询读懂执行计划、最左前缀与常见索引失效，再用多会话实验理解 MVCC 与锁竞争。当前任务与验收见[方向计划](plan.md)，复习入口见[面试题索引](interview.md)。

| 序号 | 实验 | 动手问题 | 重点观察 |
| --- | --- | --- | --- |
| 01 | [复合索引与执行计划](01-composite-index/README.md) | 固定数据和索引，分别按首列、非首列、两列及覆盖投影查询，MySQL 会如何访问数据？ | 记录查询条件和投影，比较访问路径、是否回表、扫描节点的估算行数与实际行数 |
| 02 | [隐式类型转换与索引访问](02-index-conversion/README.md) | 有索引的 `VARCHAR` 订单号分别与字符串和整数比较，返回同一订单时会怎样访问数据？ | 字符串覆盖查找 1 行，整数覆盖扫描 10,000 行再过滤至 1 行。[独立审核](02-index-conversion/results/audit-01.md) · [验收](02-index-conversion/results/acceptance.md) |
| 03 | [选择性与索引选择](03-selectivity/README.md) | 固定查询、投影和索引结构，改变命中比例时优化器选择什么访问路径？ | 八档均使用非覆盖索引查找，99.9% 档另有优化器跟踪。[独立审核](03-selectivity/results/audit-01.md) · [验收](03-selectivity/results/acceptance.md) |
| 04 | [MVCC 与事务可见性](04-mvcc/README.md) | 在同一事务的两次普通查询之间，由另一会话更新并提交，第二次能看到哪个版本？ | 四轮均观察到 RR `0 → 0`、RC `0 → 1`，A 提交后两组均读 `1`。[独立审核](04-mvcc/results/audit-01.md) · [验收](04-mvcc/results/acceptance.md) |
| 05 | [锁等待与死锁](05-locks/README.md) | 两个事务更新同一行时谁在等谁？逆序更新两行又会发生什么？ | 四轮均观察到同序等待后双提交，逆序触发 `1213` 并回滚一个事务。[独立审核](05-locks/results/audit-01.md) · [验收](05-locks/results/acceptance.md) |
| 06 | [间隙锁与范围插入阻塞](06-gap-locks/README.md) | 事务锁定读取主键范围后，另一个事务能否插入范围内的新主键？ | 四轮均观察到 RR 下插入 115 等待 A，RC 下 B 在 A 提交前插入并提交。[独立审核](06-gap-locks/results/audit-01.md) · [验收](06-gap-locks/results/acceptance.md) |

## 共享环境

MySQL 的宿主机端口段为 13300–13399，首个单实例使用 `127.0.0.1:13306` 映射容器 3306。共享编排见 [compose.yaml](_env/compose.yaml)，Compose 项目名为 `lab-mysql`。每个实验使用独立数据库，复位脚本只处理自己的数据。

## 知识地图与缺口

01 是 02/03 的读计划先修题。04 的事务边界是 05 锁诊断的先修，06 沿用 05 的等待边观测方法验证主键范围锁。01 已建立 MySQL 8.4.13 的受控基线，02 验证了字面量类型对索引访问的影响，03 验证了八档命中比例下的访问路径与行数估算。索引列函数、字符集转换、前导通配符、复制延迟、备份恢复及读写分离仍需各自验证。
