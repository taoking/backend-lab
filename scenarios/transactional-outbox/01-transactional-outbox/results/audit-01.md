# 01 事务 Outbox 独立审核

decision PASS

审核员 `outbox-01-auditor`。受审提交 `8873d0d18f9ee8c5edfbc15e2301454638953c5a`，冻结设计提交 `54912a8`。2026 年 12 月 11 日（UTC+8）从空 Compose 项目独立复跑一轮，复算实施首跑与同实例复位轮。[预注册设计](../design.md) · [独立原始输出](auditor-01/replay.txt) · [三轮原始事件复算](auditor-01/recompute.txt)

## 设计、代码与控制变量

- A/B 使用相同订单金额、拓扑、生产端提交后退出边界、恢复和消费脚本，唯一干预是生产者是否在订单事务中写入待发行。B/C 共享同一 Outbox 写入与恢复逻辑，唯一额外干预是 C 第一次收到发布确认后强制终止 Relay。各臂使用独立业务 ID 与事件 ID，且启动前用新 SQL 和 AMQP 连接核验本臂空状态。[实验驱动和观察逻辑](../experiment.php#L281) · [启动与各臂初始快照](auditor-01/replay.txt)
- 父进程通过子进程专用控制管道收取阶段、PID 和事件 ID。在 PID 实际存活时发送信号 9，读取子进程终止状态后再采集 SQL 和队列。子进程等待控制输入，父进程保持管道打开至终止。读到 `signaled=true`、`termination_signal=9` 和 `running=false` 才进入后续观察。[故障注入实现](../experiment.php#L234) · [进程退出与独立快照](auditor-01/replay.txt)
- 发布使用固定队列路由、`mandatory` 与持久消息，回调归档 ACK、Nack 和 Return，发布路径只接受同一事件的单个 ACK。随后 Relay 以自动提交更新待发行。消费者先尝试唯一键，再在同事务写流水，提交后确认成功投递，识别 `23000/1062` 后回滚并确认重复投递。实表中 `processed_events.event_id` 为主键，流水表通过自增 ID 标识每笔写入。[发布](../experiment.php#L58) · [Relay 与消费事务](../experiment.php#L157) · [MySQL CLI 核验](auditor-01/server-final.txt)
- README 提供完整五步入口、预期现象、实测档案及应用边界。复位按外键依赖从流水到订单删除数据，在同事务提交后删队列，再用 seed 重建并核验空状态。[五步入口](../run.sh) · [复位实现](../experiment.php#L328) · [运行说明](../README.md)

## 独立环境与实测

Docker Desktop 29.4.2、Compose v5.1.3、Linux arm64。运行时核验 PHP CLI 8.4.28、PDO MySQL、php-amqplib 3.7.5、MySQL 8.4.13、RabbitMQ 4.3.4。项目启动前容器、卷、网络均为空，启动和正式采样时观察到的 Docker 容器都属于本题。运行时 CPU 和内存限制与设计一致，网络为 internal，三个容器的宿主端口绑定均为空。实施与审核的 MySQL 服务 UUID 分别为 `c635be93-f4b8-11f1-9d8c-8a3fffec5225` 与 `799b5d9a-f4b9-11f1-b73a-06f65f66d95b`，容器 ID 和启动时间也不同。审核复用 Docker 构建缓存，Compose 重建了运行实例。结论比较确定性状态和计数，记录了采样期间宿主负载。[环境记录](auditor-01/environment.txt) · [构建和就绪探针](auditor-01/up.txt) · [实施环境](executor-01/environment.txt)

| 组 | 生产退出后订单 / 待发 / Ready | 最终待发 / 已发 | 发布 Confirm ACK | 交付 / 消费 ACK | 唯一键冲突 | 流水 / 金额 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 1 / 0 / 0 | 0 / 0 | 0 | 0 / 0 | 0 | 0 / 0 分 |
| B | 1 / 1 / 0 | 0 / 1 | 1 | 1 / 1 | 0 | 1 / 100 分 |
| C | 1 / 1 / 0 | 0 / 1 | 2 | 2 / 2 | 1 | 1 / 100 分 |

A 的 Relay 查询返回空，受测恢复流程下未发生发布尝试。B 的 PID 65 发布 `event-B` 收到 ACK 后更新 1 行，消费前队列 ready 为 1。C 的 PID 68 首次发布 `event-C` 并收到 ACK，由 SIGKILL 终止。终止后独立 SQL 连接 28 读到 `sent_at=NULL`，队列 ready 为 1。PID 69 选中同一待发行，第二次发布得到 ACK，更新 1 行，队列 ready 升至 2。两个投递的 delivery tag 为 1 和 2，`redelivered` 均为 `false`。第一个投递先写入事件键与 100 分流水再 ACK，第二个投递因主键冲突回滚后 ACK。主对照的发布回调均为 ACK。[独立原始输出](auditor-01/replay.txt)

回滚探针在连接 34 各插入 1 行订单和 Outbox 后主动回滚。该进程正常退出，连接 35 查询两张表均为 0，Relay 选不到待发行，队列 ready 为 0。末态再用 MySQL CLI 的连接 38 核验 3 笔订单、B/C 两条已发送记录、2 个去重键及各 100 分的 B/C 流水，回滚探针在两表均为 0。末态 `rabbitmqctl` 读取专用持久 Classic 队列的 ready、unacked 和 consumers 均为 0。管理接口在同一队列记录 publish/get/ack 各 3 次、redeliver 0 次，与按事件 ID 得出的 A/B/C 复算一致。[回滚轨迹](auditor-01/replay.txt) · [服务端末态](auditor-01/server-final.txt) · [Broker 原始计数](auditor-01/broker-stats.txt)

## 教学有效性与边界

L2 通过。A/B 的独立 SQL 快照定位到可恢复待发行的差异，后续的队列 ready 和发布回调验证这条记录产生实际交付。C 的首次 ACK 和退出后快照同时证明消息已入队、待发资格仍在，第二个 PID 的 ACK、队列 1 → 2 和两条首次投递验证了重复发布。流水金额由 MySQL 的实际行和唯一键冲突说明。独立复算直接读取原始退出、回调、队列、交付、事务和 SQL 事件，排除了应用汇总 `group_result`。设计的反证信号均有对应观测。[复算](auditor-01/recompute.txt) · [代码和实测 SQL 的主键定义](auditor-01/server-final.txt)

结论限于这组固定版本、单节点、单路由、串行 Relay 和单消费者，以及 InnoDB 事务内的流水副作用。A 的零交付适用于该 Relay 恢复路径和专用队列。消息顺序、多 Relay 并发、Broker 集群故障、外部副作用和吞吐均属于独立验证范围。[预注册边界](../design.md) · [实现说明的局限](../README.md#局限)

## 同实例复位与清理

复算实施首轮、同实例复位轮及本次审核轮的计数和状态一致。实施的复位实录中，三个容器 ID 和启动时间前后相同，复位删除 orders 3、outbox 2、processed_events 2、ledger 2，重新 seed 后四表、队列和订阅者计数均为 0。独立审核按确定性判据复跑一轮，执行 `./run.sh up`、`./run.sh seed`、`./run.sh run`、`./run.sh down` 均退出 0。运行时 PHP 语法与依赖检查、MySQL CLI、`rabbitmqctl`、管理接口和独立 Python 3 复算也全部通过。Compose 清理后按标签核验容器、卷和网络均为 0，场景没有 `.lab-data` 目录。归档服务日志掩码了 MySQL 随机生成的临时 root 密码。[实施复位](executor-01/after-reset.txt) · [复算](auditor-01/recompute.txt) · [服务日志](auditor-01/container-logs.txt) · [独立清理](auditor-01/cleanup.txt)
