# PHP 06 Laravel 队列重复执行与业务幂等 · 独立审核

decision PASS

审核员 `php-06-auditor` 于 2026-12-11（UTC+8）审核实施提交 `bc82ea5`。根据[确认设计](../design.md)执行一轮干净环境复跑，并独立复算实施首跑、实施复位重跑与审核复跑三轮的原始事件。

## 静态审查

- [控制器](../experiment.php)的两臂各投递一条任务和一个业务 ID，队列和业务行互相隔离。worker 选项和 8 秒放行安排一致。真实 `queue:work` 的 `JobProcessing` 从 Redis ZSET 读取预约成员和分值，`JobProcessed` 记录处理完成。原始事件区分未领到任务、第二次领取与两次正常结束。[侦听器](../app/QueueObservation.php) · [复跑日志](auditor-02/replay.txt)
- [业务任务](../app/PostLedgerJob.php)在两个组别均使用真实 PDO 事务。直接组插入同样的流水后提交，去重组先执行普通 `INSERT` 抢占业务主键。仅该语句的 `23000 / 1062` 导向显式整笔回滚并正常返回，其他异常回滚并继续抛出。InnoDB 遇到重复键会回滚失败的语句，应用显式回滚剩余事务。流水表的业务 ID 使用非唯一索引，因而重复流水只由实验选择的去重逻辑拦住。[表结构](../schema.sql) · [MySQL InnoDB 错误处理](https://dev.mysql.com/doc/refman/8.4/en/innodb-error-handling.html)
- 五个入口与文档相符。复位从本题独享的 Redis DB 0 清除实验状态，以同一 MySQL 事务删除两表数据。核对实施记录中三个容器 ID 和 Redis run ID 复位前后相等，复位输出的 MySQL 实例 UUID 与实施首跑一致。Redis 键、流水、去重记录依次从 `5 / 4 / 2` 降到 `0 / 0 / 0`，复位后首个流水 ID 为 6，接续首跑最后提交的 ID 5。[入口](../run.sh) · [实施复位实录](executor-03/after-reset.txt) · [独立复算](auditor-02/recompute.txt)

## 独立复跑

前置检查确认 `lab-php` 无旧容器、卷或网络。新实例三容器 ID、Redis run ID、MySQL 实例 UUID 均与实施批次不同。实际版本为 PHP 8.4.28（`pcntl`、`pdo_mysql`）、Laravel 13.46.0、Predis 3.8.0、Redis 8.8.1、MySQL 8.4.13，容器限额与设计一致。采样前及结束时均无其他运行中的 Compose 服务，宿主机 1 分钟负载均值为 2.62 和 3.26。耗时用于验证顺序和放行窗口。[环境](auditor-02/environment.txt) · [清理](auditor-02/cleanup.txt)

| 对照 | UUID 对齐及 worker PID（A / B） | B 处理事件晚于 A 的预约分值 | B 完成早于 A 放行信号 | 流水 / 金额 / 去重 |
| --- | --- | ---: | ---: | --- |
| 直接写入 | 2 次同 UUID，55 / 58 | 67.657 ms | 5,917.967 ms | 2 / 200 分 / 0 |
| 同事务去重 | 2 次同 UUID，61 / 64 | 183.979 ms | 4,915.219 ms | 1 / 100 分 / 1 |

- 两臂各核对一条种子消息、尝试 `1 → 2`、不同 PID、对应的 ZSET 分值与两个 `JobProcessed`。B 在原预约到期前分别出现 2 次和 3 次空轮询，随后领取同一 UUID。按分值及 `epoch_us` 复算到期，按 `mono_ns` 对齐放行与完成。两个放行分别比目标晚 2.844 ms 和 4.436 ms，均在代码规定的 250 ms 范围内。无超时、失败、其他工作异常、第三次领取或 Redis 队列残留。[复跑日志](auditor-02/replay.txt) · [独立复算](auditor-02/recompute.txt)
- 直接组 B/A 在连接 11/12 各提交一次。去重组 B 在连接 14 插入主键及流水并提交，A 在连接 15 收到 `23000 / 1062`，原始错误明确为 `operation_claims.PRIMARY` 上同一业务 ID 的冲突，随后回滚。两臂分别由查询连接 13/16 对账。审核另外通过 MySQL CLI 连接 19 核对两张 InnoDB 表、索引、明细和分业务合计，结果与原始事件一致。[复跑日志](auditor-02/replay.txt) · [独立 SQL 查询](auditor-02/sql-verify.txt)
- 回滚探针使用独立业务 ID `php06-rollback`。写连接 17 暂存两表各一行，流水 ID 4。读连接 18 在回滚前后看到两表均为零。使用同一业务 ID 重试并提交后，两表各一行，金额 100 分，流水 ID 5。独立 CLI 查询也只看到探针的 ID 5。实施两个成功批次的探针与上述计数一致。[复跑日志](auditor-02/replay.txt) · [独立 SQL 查询](auditor-02/sql-verify.txt) · [独立复算](auditor-02/recompute.txt)

## 教学有效性与边界

L2 通过。六个实验臂均发生两次重叠处理，且两次都触发 `JobProcessed`。只有引入主键去重的三臂出现 `1062` 和显式回滚，独立对账的入账结果稳定为 100 分。直接写入三臂均为 200 分。回滚探针把「处理正常结束」、「事务提交」和「记录对其他连接可见」落实为分别可观察的事件。两 worker 的处理区间重叠，而 SQL 顺序为 B 提交后 A 开始事务。证据适用于当前版本和同一主库事务，唯一键的未提交竞争、跨库外部副作用、恢复与生产负载属于后续问题。[独立复算](auditor-02/recompute.txt)

## 执行检查与资源清理

- `./run.sh up → ./run.sh seed → ./run.sh run → ./run.sh down` 均退出 0。本题无宿主端口绑定，`down` 后项目容器、网络和卷为零，容器内实验文件随容器清理。[环境](auditor-02/environment.txt) · [复跑日志](auditor-02/replay.txt) · [清理](auditor-02/cleanup.txt)
- 容器内 MySQL CLI 查询、`redis-cli --scan` 及独立 Python 原始事件复算均退出 0。队列键均已移除，清理前仅保留 5 个本题清单、跟踪及放行键。[SQL 和 Redis 查询](auditor-02/sql-verify.txt) · [独立复算](auditor-02/recompute.txt)
- 首次审核采集的标准输入重定向失误导致脚本在启动检查后进入清理。该批仅保留启动和清理记录，有效审核轮次为第二批的新实例复跑。[首次采集诊断](auditor-01/diagnostic.txt)
- `python3 scripts/lab.py` 和 `python3 scripts/lab.py --base bc82ea5` 均退出 0，状态为 `AUDITED`。治理单测 `python3 -m unittest discover -s scripts -p 'test_*.py'` 通过 10 项，`git diff --cached --check` 退出 0。容器日志已遮盖初始化生成的临时 MySQL root 密码。
