# PHP · 06 Laravel 队列重复执行与业务幂等

Redis 预约到期后，两次领取可以各自执行同一笔业务操作。MySQL 将业务唯一键与流水放入同一事务，实测使两次尝试的入账金额从直接写入的 `2 × 100 = 200` 分降为 `1 × 100 = 100` 分。[首跑原始输出](results/executor-03/fresh.txt)

[运行前设计](design.md)的验证深度为 L2。实验继承 [PHP 05 的预约失效](../05-queue-retry-after/README.md)，在同样的重叠执行条件下改变写入方式。

## 环境配置

| 服务 | 版本与依赖 | 资源上限 |
| --- | --- | --- |
| PHP CLI | PHP 8.4.28、Laravel 13.46.0、Predis 3.8.0，启用 `pcntl` 和 `pdo_mysql` | 2 CPU / 512 MiB |
| Redis | Redis 8.8.1，临时文件系统，关闭 RDB 和 AOF | 1 CPU / 128 MiB |
| MySQL | MySQL 8.4.13，InnoDB，数据库与应用账户均为 `php06`，使用专用临时卷 | 1 CPU / 768 MiB |

实测使用 Docker Desktop Linux arm64。Compose 项目为 `lab-php`，三服务在同一内部网络，无宿主机端口。PHP 基础镜像及 Composer 依赖文件沿用 PHP 05。就绪探针通过 Laravel Predis 执行 `PING`，并以应用账户通过 PDO 查询 MySQL 版本、实例 UUID 和两张表的行数。[编排](compose.yaml) · [镜像构建](Dockerfile) · [环境原始记录](results/executor-03/environment.txt)

## 测试代码

- [初始化 SQL](schema.sql)创建两张 InnoDB 表。`operation_claims.business_id` 是主键。流水表 `ledger` 使用自增主键，`business_id` 上是普通索引，两臂都写同样的 100 分。
- [控制器](experiment.php)为每臂只投递一次，记录初始 UUID 和待领取数量。A 先领取尝试 1 并在 `handle()` 等待，B 随后轮询。以 A 进入处理函数后的 8 秒作为放行目标，两个 worker 均使用 `retry_after=3`、`--timeout=15 --tries=2 --sleep=1`、`block_for=null`。
- [Laravel 事件侦听器](app/QueueObservation.php)在 `JobProcessing` 读取 Redis `:reserved`，以同一 UUID、两次尝试、不同 PID、到期分值及 `JobProcessed` 对齐时间线。
- [业务任务](app/PostLedgerJob.php)的直接组每次在事务中写流水。去重组在同一事务先向去重表执行普通 `INSERT`，只在这条语句收到 SQLSTATE `23000` 和 MySQL `1062` 时回滚并正常结束任务。其他异常继续抛出。
- [PDO 查询](app/Ledger.php)用独立连接查询两张表的实际记录和 `SUM(amount_cents)`。`php06-rollback` 另行验证两表的未提交可见性、回滚和重试。

## 运行命令

从仓库根目录进入实验目录，依次运行五个子命令。

```sh
cd labs/php/06-queue-idempotency
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

`reset` 清空 Redis 实验实例的 DB 0 和两张 MySQL 表，保留三个容器、MySQL 实例 UUID 和流水自增序列。`down` 删除容器、项目网络与 MySQL 实验卷。

## 预期现象

两组均应看到 A 的预约到期后，B 领取同 UUID 的尝试 2，并在 A 放行前完成。随后 A 也应正常触发 `JobProcessed`，最终 Redis ready、reserved、delayed 和 notify 都应为零。

| 对照 | 事务预期 | 独立连接预期 |
| --- | --- | --- |
| 直接写入 | B、A 各提交一次 | 2 笔流水共 200 分，0 条去重记录 |
| 同事务去重 | B 成功插入唯一键和流水并提交，A 遇到 `23000 / 1062` 并回滚 | 1 笔流水共 100 分，1 条去重记录 |

有效重叠下直接组仅一笔，或去重组有预期冲突仍产生两笔，分别会推翻对应预期。回滚或提交后的观察只看到去重记录和流水中的一项，会推翻本探针的原子性预期。重叠、SQL 错误码或独立末态证据缺失，以及出现超时、失败事件、第三次尝试或其他 SQL 异常，均判为证据不足。[运行前设计](design.md#对照机制与判据)

## 真实运行结果

2026 年 12 月 11 日（UTC+8），空实例首跑及同实例复位重跑都复现了两臂的差异。复位前有 5 个 Redis 键、4 笔流水、2 条去重记录（包含独立探针），复位后均为 0。三个容器 ID、Redis run ID 和 MySQL 实例 UUID 保持一致。[运行环境](results/executor-03/environment.txt) · [首跑](results/executor-03/fresh.txt) · [复位重跑](results/executor-03/after-reset.txt)

| 轮次 | 对照 | 尝试次数 | 流水数 / 金额 | 去重记录 | B 在 A 放行前完成 |
| --- | --- | ---: | --- | ---: | ---: |
| 首跑 | 直接写入 | 2 | 2 笔 / 200 分 | 0 | 4,914 ms |
| 首跑 | 同事务去重 | 2 | 1 笔 / 100 分 | 1 | 4,916 ms |
| 复位重跑 | 直接写入 | 2 | 2 笔 / 200 分 | 0 | 5,922 ms |
| 复位重跑 | 同事务去重 | 2 | 1 笔 / 100 分 | 1 | 4,923 ms |

B 的领取在 A 的预约到期后 65–371 ms，且使用同一 UUID 和不同 PID。表中的时间差以放行事件的单调时钟减去 B 的 JobProcessed 单调时钟计算。去重组两轮均在 A 的去重 INSERT 观察到 SQLSTATE **23000** 和 MySQL **1062**，两轮四臂均无超时或失败事件，Redis 末态均为空。[原始记录复算](results/executor-03/recompute.txt)

MySQL 独立探针两轮的记录数相同。写连接在提交前看到两表各 1 条。读连接在回滚前、回滚后都看到两表为 0。同一业务 ID 重试并提交后，两表各出现 1 条，流水合计 100 分。[回滚探针原始记录](results/executor-03/rollback-probe.txt)

前两次执行分别在入口编译和种子任务加载阶段失败，修复函数名冲突及 Laravel 导入后重新从空环境执行。两批失败及清理已保留，最终三服务、项目网络和临时卷均已移除。[第一次失败](results/executor-01/failure.txt) · [第二次失败](results/executor-02/failure.txt) · [最终清理](results/executor-03/cleanup.txt)

## 原理分析

Laravel Redis 队列领取后把任务写入有到期分值的 `:reserved`。worker 轮询时会把已到期预约移回待领取队列。B 读到了分值已到期的任务，并以尝试 2 进入 `handle()`。A 的进程仍在等待放行，因此 Redis 预约的到期和 A 醒来后的事务都可以发生。两组均观察到 B 先完成再放行 A，重复执行的条件一致。[首跑原始输出](results/executor-03/fresh.txt)

去重组 B 提交后，主键对应的去重记录和流水都已可见。A 执行同一业务 ID 的去重 `INSERT` 时直接收到 MySQL `1062`，所以应用在流水写入前回滚 A 的事务。业务 ID 代表同一入账意图，Laravel UUID 则用于核对队列中的领取轨迹。[首跑原始输出](results/executor-03/fresh.txt)

独立探针从写连接读到了未提交的两条记录，读连接仍看到两表都为空。主动回滚后读连接仍为空，随后同一业务 ID 重试提交，两张表各出现一条，说明本次业务幂等记录和流水可以一起回滚、一起提交。[回滚探针](results/executor-03/rollback-probe.txt)

## 局限

实验固定在所列版本、同一主库、单笔 100 分入账和两个 worker。两个 `handle()` 的执行区间重叠，SQL 写入按 B 提交在先、A 尝试在后，因此对同时竞争同一个未提交唯一键时的锁等待和死锁没有观测。Docker 共载只记录运行背景，耗时用于核对事件先后。

结论覆盖同一个 MySQL 事务中的写入。外部调用、跨库效果、幂等键的生命周期、上游重复投递、崩溃恢复、MySQL 故障切换与生产负载需要单独验证。

## 面试要点

- **消息处理了两次，为什么只入账一次？** B 先在同一事务提交业务主键和流水，A 的去重 INSERT 收到 `1062` 后回滚，独立查询只找到一笔 100 分。[首跑原始输出](results/executor-03/fresh.txt)
- **为何去重记录和流水要在同一事务？** 回滚探针中两者暂存后同时回滚，重试才同时提交，避免前一次失败留下阻止重试的去重标记。[回滚探针](results/executor-03/rollback-probe.txt)
- **看到两个 `JobProcessed` 能推断什么？** 两次处理都正常返回。去重组的 A 正常返回但已回滚，入账次数需要以独立 SQL 查询为准。[复位重跑](results/executor-03/after-reset.txt)
