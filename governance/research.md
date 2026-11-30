# 专题研究地图与选题

每行是负责边界和启动用的地图。具体产品开工后由 Owner 在现有方向 README 细化为能力节点、先修关系、版本/来源、关联题号、缺口、优先依据和下一次评估触发条件，在方向 plan.md 登记实际领取的题。产品开工前以本表作索引；跨产品问题先查 scenarios 和相关方向。相同机制优先扩展原题，只为不同假设或独立环境分题。

| Owner | 基础与核心机制 | 性能、生产故障 | 架构与选型 | 首要研究问题 |
| --- | --- | --- | --- | --- |
| MySQL | B+树、统计信息、MVCC、锁、redo/binlog | 慢查、计划漂移、锁等待、复制延迟 | 索引宽度、读写分离、恢复目标 | 用 01 建立读计划方法，再测 02/03 改写和选择性 |
| Redis | 编码、单线程执行、过期、持久化 | 热键、大键、淘汰、复制积压 | 哨兵/Cluster、缓存一致性 | 固定吞吐改变值大小，区分执行耗时与排队 |
| Java / JVM | 内存模型、线程池、类加载、GC | 排队、停顿、堆外耗尽 | 虚拟线程与有界池、收集器选择 | 同负载下定位队列增长与服务时间 |
| Spring / Spring Cloud | Bean 生命周期、事务代理、调用链 | 连接池等待、超时、重试放大 | 同步/异步、限流熔断边界 | 固定超时预算，测多层重试如何放大流量 |
| RabbitMQ / Kafka | 确认、投递、分区/队列、位点 | 重投、积压、消费倾斜 | 顺序、吞吐、持久性取舍 | 消费者提交与业务写入间中断如何影响重复 |
| StarRocks / Doris / OLAP | 列存、分片、执行算子、物化视图 | 倾斜、内存溢写、导入与查询竞争 | 模型、预聚合、新鲜度成本 | 固定查询与数据，比较分布键对交换量的影响 |
| PHP / Laravel / Hyperf | 请求生命周期、容器、常驻进程、协程 | 工作者堆积、跨请求状态、内存增长 | FPM/常驻并发、队列幂等性 | 复用 worker 时请求状态何时残留 |
| Linux / Docker / Kubernetes / Observability | 调度、cgroup、namespace、探针、指标与追踪 | throttling、OOM、重启、观测盲点 | 限额、副本、监控开销 | 固定负载对照 CPU 限额与尾延迟、节流计数 |

每次领取任务、版本升级、验证失败或季度复盘，Owner 用六个维度（基础、原理、性能、生产故障、架构、选型）核对覆盖，在方向计划记下最重要缺口和推迟理由。先找版本化官方文档、相关源码位置及可追溯工程案例，分别记录已核对的来源、尚缺的证据、版本差异与待证假设。按生产影响、现有证据缺口、依赖和本机资源综合排优先级。交给 Director 的任务包含判定可证伪的最小对照与退出条件。Reviewer 抽查资料是否支持结论，Auditor 在里程碑复查重复和过时题。

## 开题时要固定的版本与第一手资料

以下入口供各 Owner 从具体版本追溯行为。领取时把所用小版本、配置、源码 tag 与案例的运行条件写入本题设计；滚动文档的当前内容只作检索入口。

| 方向 | 版本与对照的切入点 |
| --- | --- |
| MySQL | 记录小版本、索引、统计信息和优化器开关。联合索引规则与本次访问路径分别查证。[多列索引](https://dev.mysql.com/doc/refman/8.4/en/multiple-column-indexes.html) · [执行计划](https://dev.mysql.com/doc/refman/8.4/en/explain.html) |
| Redis | 记录服务端版本、持久化配置、客户端与服务端各自的延迟观测；先做同机基线，再测数据大小。[延迟诊断](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/latency/) |
| Java / JVM | 记录 JDK 构建、GC 参数、并发上限与外部连接池；虚拟线程的行为按 JDK 版本核对。[Java 21 虚拟线程](https://docs.oracle.com/en/java/javase/21/core/virtual-threads.html) |
| Spring / Spring Cloud | 分别固定 Framework、Boot 与 Cloud BOM；区分事务代理边界和下游重试策略，给每层记录调用次数。[Spring 声明式事务](https://docs.spring.io/spring-framework/reference/data-access/transaction/declarative/annotations.html) |
| RabbitMQ / Kafka | 分别记录 broker、客户端与确认/位点配置，再以同一业务键比对重复副作用。[RabbitMQ 确认机制](https://www.rabbitmq.com/docs/confirms) · [Kafka 分版本文档](https://kafka.apache.org/documentation/) |
| StarRocks / Doris | 固定产品版本、数据模型、分桶和并行度，在各自的 profile 中定位交换量和最慢实例后再跨产品比较。[StarRocks Profile](https://docs.starrocks.io/docs/best_practices/query_tuning/query_profile_overview/) · [Doris Profile](https://doris.apache.org/docs/dev/query-acceleration/query-profile/) |
| PHP / Laravel / Hyperf | 分别固定 PHP、扩展、框架和 worker 生命周期。复用进程与重建进程使用相同请求序列。[Laravel 12 队列](https://laravel.com/docs/12.x/queues) · [Hyperf 协程文档](https://github.com/hyperf/hyperf/blob/master/docs/zh-cn/coroutine.md) |
| Linux / Docker / Kubernetes / Observability | 固定宿主内核、cgroup 版本、容器运行时、Pod 请求/限额和采样间隔，对齐节点与应用时间窗。[内核 cgroup v2](https://docs.kernel.org/admin-guide/cgroup-v2.html) · [Kubernetes 资源管理](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/) |
