# RabbitMQ 02 验收书

2026-12-03（新加坡时间），统筹者 `rabbitmq-02-coordinator` 核验实施提交 `8515243`、独立审核提交 `d01f11a` 和四轮原始证据后签收。

decision PASS

| 门禁 | 核验结果 |
| --- | --- |
| 1 选题确认与假设 | 用户确认 02 的 PHP 发布侧最小对照，预注册了无匹配绑定时的 Confirm 与 Return 顺序。[设计](../design.md) |
| 2 环境与版本 | RabbitMQ 4.3.4、PHP 8.4.26、php-amqplib 3.7.5 和固定镜像摘要。两方均用 2 CPU、1 GiB 与专用 vhost。[实施环境](executor-01/environment.txt) · [审核环境](auditor-01/environment.txt) |
| 3 清晰实现与命令 | 五步入口完成双阶段实跑，发布回调和实际交付在 PHP 中直接记录。[程序](../experiment.php) · [运行方法](../README.md#运行命令) |
| 4 事前预期 | A 预期发布 ACK 而实际取空，B 预期 Return 312 后发布 ACK 而实际取空，C 预期 ACK 且实际交付一次。[对照表](../design.md#对照与预期) |
| 5 真实原始证据 | 统筹独立复算四轮原始 JSON。共 12 次发布 ACK、4 次 Return、0 次发布 NACK。A、B 实际取空，C 每轮读出 1 条并 ACK。[实施首跑](executor-01/fresh.txt) · [实施复位](executor-01/after-reset.txt) · [审核四轮比对](auditor-01/comparison.txt) |
| 6 原理分析 | Broker 确认可与 `NO_ROUTE` 同时适用于一次发布。B 的真实回调均先退回再确认，队列通过同步取消息独立验证。[原理分析](../README.md#原理分析) · [独立复位](auditor-01/after-reset.txt) |
| 7 变量控制 | A、B 固定交换机、路由键、ID、载荷、Confirm 与同步队列检查，只改变 `mandatory`。C 使用唯一匹配路由校验正常投递。[实现](../experiment.php) · [独立首跑](auditor-01/fresh.txt) |
| 8 局限与版本边界 | 结论覆盖该版本下 AMQP 0-9-1 的发布确认和路由。消费崩溃、Broker 故障和持久化故障需各自对照。[设计](../design.md) |
| 9 独立静态审核 | 独立审核员核对实际回调来源、同 ID 关联、唯一绑定、发布层与消费层的观察证据。[独立审核](audit-01.md) |
| 10 干净环境复跑 | 审核容器 `31fa17af9bcc` 与实施容器 `5a9dff16884f3` 不同，复位各自保留同一容器。统筹确认项目容器、网络、卷、绑定数据和两端口均已释放。[实施清理](executor-01/cleanup.txt) · [审核前检查](auditor-01/preflight.txt) · [审核清理](auditor-01/cleanup.txt) |
| 11 工程迁移与面试要点 | 将路由退回与发布确认分别记录，并用实际投递区分发布、路由和消费三个环节。[面试索引](../../interview.md) |

sha256 33f0eed50f1ecc4badcd7885091fc0d441f65a3a22e49ce3b0972d31c92340b1
