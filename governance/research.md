# 专题知识地图与候选选题库

本表是 [技术实验负责人（Topic Owner）](../.agents/skills/lab-topic-owner/SKILL.md) 在用户点名某个方向时的**选题启发库（Menu Seed）**，而非写死的默认执行指令。每次开启新产品或新实验时，负责人结合本表与官方文档，向用户提供 3～5 个候选实验题目、客户端技术栈选项和最小对照方案，**由用户拍板确认本次验证哪些内容**后再写入对应 `labs/<产品>/README.md` 与 `plan.md`。

| 技术方向（按具体产品独立建目录） | 核心机制切入点 | 高频生产故障与性能痛点 | 常见候选实验题目示例（供与用户确认选型） |
| --- | --- | --- | --- |
| **MySQL** | B+ 树索引、优化器成本、MVCC、锁、redo/binlog | 索引失效慢查、计划漂移、幻读/不可重复读、死锁 | ① 复合索引与覆盖查询 ② 隐式转换/函数导致索引失效 ③ 选择性与回表成本 ④ RC/RR 下 MVCC 可见性 ⑤ 行锁等待与死锁诊断 |
| **Redis** | 对象编码、单线程事件循环、过期淘汰、持久化 | 大 Key 阻塞、热 Key 倾斜、内存满淘汰、主从切换丢数据 | ① 大 Value 对同实例尾延迟影响 ② 大集合阻塞删除与渐进扫描 ③ `maxmemory-policy` 内存淘汰对比 ④ 热 Key 倾斜与本地缓存/分片 ⑤ 主从故障切换与复制积压 |
| **Java / JVM** | 内存模型、平台线程池、虚拟线程、GC 收集器 | 队列堆积、虚拟线程 Pinning、Full GC 停顿、OOM | ① 线程池核心/最大线程与拒绝策略对照 ② 虚拟线程 vs 平台线程阻塞 I/O 吞吐与 Pinning ③ 堆内存分配与 G1/ZGC 停顿观测 ④ 常见内存泄漏与排查 |
| **Spring Cloud** | 动态代理、负载均衡、熔断限流、分布式追踪 | 下游慢调用级联雪崩、多层重试流量放大、上下文丢失 | ① 无保护慢下游引发线程池耗尽（雪崩基线） ② 熔断降级与超时预算联动 ③ 滑动窗口/令牌桶限流对照 ④ 跨服务重试放大与 TraceId 链路贯通 |
| **RabbitMQ / Kafka**（分别建 `rabbitmq`、`kafka`） | 队列/分区模型、投递确认、消费位点、死信与流控 | 消息静默丢失、重复消费、毒丸死循环、百万级积压 | **RabbitMQ**：① Classic vs Quorum vs Stream 队列类型 ② Confirm + Return + ACK 防丢失链路 ③ 消费失败重试风暴与 DLX / `delivery-limit` ④ 消息积压与 `prefetch` 流控<br>**Kafka**：① `acks` 与副本持久性 ② 位点提交时机与丢失/重复消费 ③ 消费积压、分区数与 Rebalance 停顿 ④ 批量压缩对吞吐的影响 |
| **StarRocks / Doris**（分别建 `starrocks`、`doris`） | 列式存储、数据模型（明细/聚合/主键）、分区分桶、CBO | 分桶倾斜、Shuffle 网络瓶颈、大查询内存溢写、高频导入合并 | ① 明细/聚合/主键模型建模与更新代价 ② 分桶键与排序键对裁剪和 Shuffle 交换量的影响 ③ 同步/异步物化视图加速透明改写 ④ 查询 Profile 瓶颈定位 |
| **PHP（Laravel / Hyperf / PHP 8.x）** | FPM 生命周期、Swoole 协程调度、常驻内存容器、JIT/纤程 | 队列任务超时重发、协程上下文/单例状态串扰、常驻内存泄漏 | ① Laravel 队列失败重试、`retry_after` 与幂等防重 ② Hyperf 协程并发 I/O vs 同步阻塞退化 ③ 常驻内存下全局变量/请求状态污染复现与隔离 ④ PHP 8.x 核心新特性与 JIT 对照 |
| **Kubernetes**（及容器底层） | Pod 生命周期、探针、cgroup CPU/Memory 限制、HPA | CPU Throttling 尾延迟飙升、OOMKilled、探针配置不当引发重启风暴、扩容滞后 | ① Readiness / Liveness 探针失配导致流量黑洞或无限重启 ② CPU Request/Limit 节流（`nr_throttled`）与内存 OOMKilled ③ Graceful Shutdown 优雅下线零报错 ④ HPA 指标扩缩容响应延迟验证 |

## 立项时需锁定的版本与一手参考入口

负责人起草 `design.md` 时，须将具体镜像小版本、关键配置参数及官方参考入口写入文档，便于审核员按同一版本口径核查：

| 方向 | 版本锁定要点与官方一手文档入口 |
| --- | --- |
| MySQL | 锁定 8.0 / 8.4 具体小版本、统计信息采样页与 `optimizer_switch`。[多列索引](https://dev.mysql.com/doc/refman/8.4/en/multiple-column-indexes.html) · [EXPLAIN](https://dev.mysql.com/doc/refman/8.4/en/explain.html) |
| Redis | 锁定服务端版本、持久化开关与客户端网络拓扑。[延迟诊断](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/latency/) · [内存淘汰](https://redis.io/docs/latest/develop/reference/eviction/) |
| Java / JVM | 锁定 JDK 21+ 具体发行版、GC 类型、堆大小与并发压测线程数。[Java 21 虚拟线程](https://docs.oracle.com/en/java/javase/21/core/virtual-threads.html) |
| Spring Cloud | 锁定 Spring Boot 与 Spring Cloud BOM 版本，区分连接/读取超时与重试层数。[Spring Cloud CircuitBreaker](https://docs.spring.io/spring-cloud-circuitbreaker/reference/) |
| RabbitMQ / Kafka | 锁定 Broker 版本、队列/Topic 类型、客户端库及确认/位点参数。[RabbitMQ 队列与确认](https://www.rabbitmq.com/docs/confirms) · [Kafka 文档](https://kafka.apache.org/documentation/) |
| StarRocks / Doris | 锁定 FE/BE 版本、分桶数与并行度，基于原生 Query Profile 取证。[StarRocks Profile](https://docs.starrocks.io/docs/best_practices/query_tuning/query_profile_overview/) · [Doris Profile](https://doris.apache.org/docs/dev/query-acceleration/query-profile/) |
| PHP | 锁定 PHP 8.x 小版本、Swoole 版本及 Laravel / Hyperf 版本，统一请求序列。[Laravel Queues](https://laravel.com/docs/12.x/queues) · [Hyperf 协程](https://hyperf.wiki/3.1/#/zh-cn/coroutine) |
| Kubernetes | 锁定本地集群工具（kind / k3s）与 K8s 版本、cgroup v2 指标路径及采样窗口。[cgroup v2](https://docs.kernel.org/admin-guide/cgroup-v2.html) · [K8s 资源管理](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/) |
