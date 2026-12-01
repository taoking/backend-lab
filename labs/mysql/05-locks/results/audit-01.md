# MySQL 05 独立审核

审核员 `mysql-05-auditor` 于 2026-12-01 在 `lab/mysql-05-locks` 审核提交 `4e893e7`。受审运行入口、种子、编排与事务脚本与实施提交 `a2b30f4` 一致。预注册设计和共享 Compose 与确认提交 `9799458` 一致。[预注册设计](../design.md) · [实验说明](../README.md) · [审核环境](auditor-01/environment.txt)

decision PASS

## 静态审查

| 项目 | 核对结果 |
| --- | --- |
| 变量控制 | 两组启动前均恢复并检查两行零值，分别用两个新连接开启显式事务。A 始终按主键 1、2 各加 1，B 始终各加 10，组间只反转 B 的主键顺序。两组共用同一调度流程、RR 隔离级别、30 秒服务端锁超时和相同主键表结构。调度按语句回执或已观测的等待关系推进。[种子 SQL](../seed.sql) · [事务编排](../lock_lab.py#L174) |
| 运行入口及可读性 | 五个 Make 入口均对应单项操作。局部 Compose 配置启用 Performance Schema 和死锁检测，实际采用容器内 Unix socket。`reset` 只删除实验库。编排层集中管理客户端输入、完成标记和超时，事务顺序可从 `run_case` 直接读取。[运行入口](../Makefile) · [实验覆盖配置](../compose.yaml) · [事务编排](../lock_lab.py#L174) |
| 证据与结论 | 临时等待由 `data_lock_waits` 对应 `data_locks` 的请求者、阻塞者与索引记录取证。死锁由双方本轮连接号、冲突 SQL、记录锁、`1213 (40001)` 和 InnoDB 报告共同确认。B 的第一笔更新已返回成功，最终行值仅含 A 的增量，并且最终读数采集前未发出显式回滚，验证 B 整笔事务已撤销。[独立首跑](auditor-01/fresh.txt) · [独立复位重跑](auditor-01/after-reset.txt) · [MySQL 死锁示例](https://dev.mysql.com/doc/refman/8.4/en/innodb-deadlock-example.html) |
| 适用边界 | 独立验证范围为 MySQL 8.4.13 / aarch64、两个已存在主键记录与本题事务交错。报告解析依赖这一版 `SHOW ENGINE INNODB STATUS` 的文本格式。两轮的受害者均为 B，变量设计与代码允许 A 或 B 被回滚。采样只用于确认等待关系，未计量业务等待时长、验证范围锁或业务重试。[预注册边界](../design.md#复跑与边界) · [事务编排](../lock_lab.py#L156) |

## 独立复跑

从空 `lab-mysql` 项目开始，执行 `make up → make seed → make run → make reset → make seed → make run → make down`，七次调用均退出 0。服务端 8.4.13 / aarch64，两项检测均为 1，镜像摘要与实施批相同。审核容器 `2d74bf0eba0b` 与实施容器 `8cf87c95efcb` 不同。审核实例 UUID `d2f76162-ed5e-11f1-95e2-760f57b56a5c`，实施实例 UUID `59eb2c16-ed5e-11f1-b572-96e7551783aa`。新实例实验库数量为 0，复位后剩余实验库数量为 0，审核首跑与复位轮的 UUID 一致。[环境](auditor-01/environment.txt) · [首跑](auditor-01/fresh.txt) · [复位重跑](auditor-01/after-reset.txt) · [实施环境](executor-02/environment.txt)

| 对照 | 独立首跑 | 独立复位重跑 |
| --- | --- | --- |
| 同序 | B `16` 等 A `14` 持有的主键 1 记录锁。A 提交后 B 继续，两者均提交，最终 `[11, 11]`。 | B `22` 等 A `23` 持有的主键 1 记录锁。两者均提交，最终 `[11, 11]`。 |
| 逆序 | A `18` 等 B `19` 持有的主键 2 记录锁。B 再请求主键 1，收到 `1213 (40001)`。死锁报告确认回滚 B，A 提交，最终 `[1, 1]`。 | A `27` 等 B `25` 持有的主键 2 记录锁。B 收到 `1213 (40001)` 并由 InnoDB 回滚，A 提交，最终 `[1, 1]`。 |

两轮的等待行均记录 `X,REC_NOT_GAP` 和 `WAITING/GRANTED`，等待方向、主键、错误码、回滚效果和提交结果与实施批一致。`make down` 后容器、网络和卷按项目标签查询均为空，`127.0.0.1:13306` 可绑定。归档记录采用逐行文本并清除行末空白。[跨批核对](auditor-01/verification.txt) · [清理记录](auditor-01/cleanup.txt)
