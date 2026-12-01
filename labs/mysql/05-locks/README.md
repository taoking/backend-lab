# MySQL 05 · 锁等待与死锁

两个事务更新相同的订单时，按什么顺序会等待，按什么顺序会形成死锁？[运行前设计](design.md)固定两条主键记录、两个更新事务及增量，只改变事务 B 的更新顺序。

## 环境配置

依赖 Docker Compose、Make 和 Python 3.9+，Python 无需第三方依赖。[共享编排](../_env/compose.yaml)锁定 MySQL 8.4.13 镜像摘要，限定 1 CPU、1280 MiB 内存和 640 MiB 数据目录 tmpfs，监听 `127.0.0.1:13306`。[本题覆盖配置](compose.yaml)开启 Performance Schema 与 InnoDB 死锁检测。`make up` 使用实验实际使用的容器内 Unix socket 查询服务端设置，两项都启用才通过。

## 测试代码

[种子 SQL](seed.sql)建立 `lab_mysql_05.orders`，两条记录的 `amount` 初始为零。[编排脚本](lock_lab.py)使用两个持续连接的 `mysql` CLI 会话执行显式事务，再由第三个只读会话核对初始/最终值、等待关系和 InnoDB 死锁诊断。脚本从语句完成回执或真实的锁等待边推进调度。轮询间隔用于限制取样频率，所有客户端等待都有上限。

A 总是按主键 `1 → 2`，各加 1。B 各加 10，并在同序组按 `1 → 2`，在逆序组按 `2 → 1`。每组先恢复种子值，从两个新会话开始显式事务，并记录实际采用的隔离级别和锁等待超时。日志保留发送到服务器的实验 SQL、客户端错误和诊断内容，逐行去除末尾空白并标记来源会话。

## 运行命令

从本目录执行。先确认 `lab-mysql` 和 `13306` 独占。本题与其他 MySQL 实验共用 Compose 项目名。

```sh
docker compose -p lab-mysql -f ../_env/compose.yaml -f compose.yaml ps -a
make up
make seed
make run
make reset
make seed
make run
make down
```

空实例的 `existing_lab_schema` 应为 `0`。`reset` 只删除 `lab_mysql_05`，检查 `remaining_schema` 为 `0` 且实例 UUID 与 `make up` 一致。发生错误时保存当前输出，再执行 `make down` 并核对资源释放。`down` 清理独占的临时项目，销毁其中的临时数据。

## 预期现象

- 同序组中 B 请求主键 1 的锁，被 A 阻塞。A 更新主键 2 并提交后，B 完成更新并提交。最终两行均为 11。
- 逆序组中 A 请求主键 2 的锁，被 B 阻塞。B 随后请求主键 1，形成循环依赖。预期有一个事务收到 `1213 (40001)`，另一个提交。最终两行的值取决于提交者，A 提交时均为 1，B 提交时均为 10。用死锁报告与错误回执确认受害者。

## 真实运行结果

2026-12-01 由 `mysql-05-executor` 实跑。取证提交为 `586b78a`，运行入口来自 `a2b30f4`。实际服务端为 MySQL 8.4.13 / aarch64，Docker 29.4.2、Compose v5.1.3、Python 3.14.6。启动检查为 `performance_schema,innodb_deadlock_detect=1,1`。首跑前实验库数量为 0，复位后实验库数量也为 0，两轮服务器 UUID 相同。[环境](results/executor-02/environment.txt) · [首跑](results/executor-02/fresh.txt) · [复位重跑](results/executor-02/after-reset.txt)

| 组别 | 两轮均采集到的结果 | 最终两行 `amount` |
| --- | --- | --- |
| 同序 | B 等待 A 的主键 1 记录锁。快照上 B 为 `WAITING`，A 为 `GRANTED`，两者锁模式均为 `X,REC_NOT_GAP`。A 提交后 B 继续，两个事务均提交。 | `11, 11` |
| 逆序 | A 等待 B 的主键 2 记录锁。B 请求主键 1 后收到 `1213 (40001)`。死锁报告记录双方的连接号和更新 SQL，回滚的事务对应 B，A 继续并提交。 | `1, 1` |

首批外层取证脚本在健康检查后中断，未采到事务结果。修正批处理标准输入后重新建空实例，完成两轮对照。全部五种 Make 入口均成功，`down` 后项目容器、网络和卷均无残留，`127.0.0.1:13306` 可绑定。[首批诊断](results/executor-01/diagnosis.md) · [成功批清理](results/executor-02/cleanup.txt)

## 原理分析

同序组的等待关系只有 `B → A`。A 保持主键 1 的锁，同时可以取得主键 2 的锁，完成事务后释放锁，B 得以继续。逆序组先观测到 `A → B`，随后 B 请求 A 已持有的主键 1。InnoDB 死锁报告保存两条冲突 SQL 和两边持有、等待的记录锁。B 的第一条更新先前已成功返回，最终主键 2 只保留 A 的增量 1，说明 B 的第一条更新也随事务撤销。[首跑中的等待快照与诊断](results/executor-02/fresh.txt) · [MySQL 死锁示例](https://dev.mysql.com/doc/refman/8.4/en/innodb-deadlock-example.html)

线上排查可先通过 `data_lock_waits` 找阻塞与请求会话，再关联 `data_locks` 定位表和索引。针对已经解除的死锁，可读取 `SHOW ENGINE INNODB STATUS`，核对死锁发生时间、连接和 SQL。生产代码可统一事务内的资源获取顺序。对 `1213` 的重试应以整个事务为单位，具体重试条件还需检查业务幂等性。实测范围为 MySQL 8.4.13 上的两个已存在主键行，受害者和时长可随负载变化。范围锁、外键、元数据锁和重试效果待另测。[复位轮观测](results/executor-02/after-reset.txt) · [MySQL 锁等待手册](https://dev.mysql.com/doc/refman/8.4/en/performance-schema-data-lock-waits-table.html) · [MySQL 死锁处理手册](https://dev.mysql.com/doc/refman/8.4/en/innodb-deadlocks-handling.html)

## 面试要点

- **怎样定位谁在等谁？** 看 `data_lock_waits` 的请求方和阻塞方，关联 `data_locks` 的主键、模式和状态。本题的同序组看到了 B 请求主键 1 且 A 处于持有状态。[同序首跑](results/executor-02/fresh.txt)
- **死锁检测回滚到哪里？** 本题 B 的第二条语句返回 `1213 (40001)`，它已成功执行的第一条更新也被撤销。若业务需要重试，重新执行完整事务。[逆序首跑](results/executor-02/fresh.txt)
- **死锁解除后怎样还原完整循环？** 等待表反映当前关系。本题的第二条边一出现就触发检测，用 `LATEST DETECTED DEADLOCK` 补齐两条冲突语句和受害者。本题受害者恰好是 B，后续复跑应按实测受害者和提交方核对最终数据。[复位轮死锁诊断](results/executor-02/after-reset.txt)
