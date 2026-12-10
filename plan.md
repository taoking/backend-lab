# 任务看板

统筹者维护已开工方向入口、当前活跃分支和跨方向重型资源占用。单题进度统一由各方向 `plan.md` 的事件表派生，运行 `python3 scripts/lab.py` 查看实时汇总。

| 已开工方向 | 端口段 | 入口与进度 |
| --- | --- | --- |
| MySQL | 13300–13399 | [研究路线](labs/mysql/README.md) · [任务计划](labs/mysql/plan.md) · [面试索引](labs/mysql/interview.md) |
| Redis | 13400–13499 | [研究路线](labs/redis/README.md) · [任务计划](labs/redis/plan.md) · [面试索引](labs/redis/interview.md) |
| Java | 13500–13599 | [研究路线](labs/java/README.md) · [任务计划](labs/java/plan.md) · [面试索引](labs/java/interview.md) |
| RabbitMQ | 13600–13699 | [研究路线](labs/rabbitmq/README.md) · [任务计划](labs/rabbitmq/plan.md) · [面试索引](labs/rabbitmq/interview.md) |
| PHP | 13700–13799 | [研究路线](labs/php/README.md) · [任务计划](labs/php/plan.md) · [面试索引](labs/php/interview.md) |

## 综合场景

| 场景 | 保留端口段 | 入口与进度 |
| --- | --- | --- |
| MySQL 与 RabbitMQ 事务 Outbox | 13800–13899 | [路线](scenarios/transactional-outbox/README.md) · [任务计划](scenarios/transactional-outbox/plan.md) |

## 当前活跃分支与资源状态

- 已验收 37 道实验，MySQL 6 道、Redis 6 道、Java 11 道、RabbitMQ 7 道、PHP 6 道、综合场景 1 道。上阶段 GitHub 基线为 `65d59b9`。
- Redis 05 已签收。实施与审核各实跑两轮，项目容器、卷、网络、专用数据目录和回环端口 `13479` 均已释放。[Redis 05 验收](labs/redis/05-rdb-cow-thp/results/acceptance.md)
- Java 10 已签收，回环端口 `13520` 及运行资源已释放。Java 11 已签收。jcstress 动态回环端口、实验 JVM 和运行目录均已释放。[验收](labs/java/11-safe-publication-c2/results/acceptance.md)
- Redis 06（PHP）已签收。实施与独立审核共完成 12 臂，`lab-redis` 项目容器、网络、卷和临时目录已释放，实验无宿主端口。[Redis 06 验收](labs/redis/06-sentinel-failover/results/acceptance.md)
- PHP 01 → 02 → 03 已依序签收，`lab-php` 项目容器、网络、卷和回环端口 `13700`、`13701` 均已释放。[PHP 任务计划](labs/php/plan.md) · [PHP 03 验收](labs/php/03-zend-cycle-gc/results/acceptance.md)
- PHP 04 已签收。两轮实施与一轮独立复跑均复现持有首次请求组旧读 2/3、逐次传入当前请求组 0/3。`lab-php` 的容器、网络、卷和回环端口 `13702` 均已释放。[04 验收](labs/php/04-octane-worker-request/results/acceptance.md)
- PHP 05 已签收。实施首跑、复位重跑及独立复跑均观察到 3 秒组写入两次、20 秒组写入一次。`lab-php` 容器、网络和卷均已释放，无宿主端口。[05 验收](labs/php/05-queue-retry-after/results/acceptance.md)
- PHP 06 已签收。三轮均复现同一任务被领取两次，直接写入组入账两笔，同事务去重组入账一笔。项目容器、网络和卷已释放，无宿主端口。[PHP 06 验收](labs/php/06-queue-idempotency/results/acceptance.md)
- 事务 Outbox 已签收。三轮均复现一次成功补发，以及 Relay 重试的两次交付、一次入账。场景容器、网络和卷已释放，无宿主端口。[Outbox 验收](scenarios/transactional-outbox/01-transactional-outbox/results/acceptance.md)

## 本轮已验收的两项扩展

用户已确认按 Java 10、Java 11 的顺序开展。复用已验收实验作为基线，新增验证范围单独编号、独立签收。MySQL 与 RabbitMQ 本轮暂无待协调题目。

### 1. Java 10 · 虚拟线程的并发容量（L2）

- **工程问题与最小对照**。并发上升时，客户端 OS 线程和文件描述符、服务端接纳能力分别何时成为瓶颈？沿用纯 Java 和 Temurin 21，使用相同异步回包端、等待时间及请求轨迹，以 128、1,000、10,000 在途请求为候选档位。每档只更换客户端每请求一个平台线程或虚拟线程的线程工厂。
- **机制证据与判据**。对齐客户端实际在途数、OS 线程峰值、JFR 事件、文件描述符用量和服务端接纳、排队及回包时序。同档达到相当完成率且虚拟线程组使用更少 OS 线程，支持节省线程的预期。服务端先饱和或达不到目标在途数时，报告最后有效档位及最先触发的限制。[Java 方向计划](labs/java/plan.md#待协调) · [原实验设计](labs/java/02-virtual-threads-io/design.md) · [JDK 21 虚拟线程观测](https://docs.oracle.com/en/java/javase/21/core/virtual-threads.html)
- **拟用资源**。`lab/java-10-virtual-thread-capacity`，回环端口 `13520`。为正式负载采样安排独占窗口。

### 2. Java 11 · 安全发布与 C2 自旋（L3）

- **工程问题与最小对照**。定位就绪标记偶发旧读和自旋迟迟不退出的原因。沿用 Java 与 Temurin 21，消息传递使用 jcstress，自旋使用独立 JVM 和外部期限。两项分别只改变 `ready` 是否为 `volatile`。
- **机制证据与判据**。消息传递记录全部组合的频次、样本量和实际编译的标记读写指令。`ready=1` 且读到旧载荷在 `volatile` 组触发复核，普通组零命中只代表本批未观察到。自旋把写线程完成时刻、退出状态和实际运行的 C2 或 OSR 机器码对齐，检查字段读取位于循环回边内还是循环外。L3 可行性先以能取到并识别实际命中版本的机器码为准。[Java 方向计划](labs/java/plan.md#待协调) · [原实验设计](labs/java/05-safe-publication/design.md) · [JLS 17.4.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.4.5)
- **拟用资源**。`lab/java-11-safe-publication-c2`，无网络端口。jcstress 版本、样本预算和反汇编能力在定稿时确认。

### 确认后的交接

实施和审核使用不同的空白子会话。交接传任务范围、受测版本、设计路径、资源及证据入口。完整输出归档，主会话读取关键读数及异常。按题保留派工、返工和可见用量，统筹者核验证据和资源释放后签收。[实验流转与验收](governance/workflow.md)
