# RabbitMQ 05 验收书

2026-12-03，统筹者 `rabbitmq-05-coordinator` 核验设计 `bc5f696`、实施 `d263b25`、独立审核 `6a35d21` 后签收。

decision PASS

| 门禁 | 核验结果 |
| --- | --- |
| 1 选题确认与假设 | 用户确认三副本的 2/1 存活对照及 PHP CLI 栈。[设计](../design.md) |
| 2 环境与版本 | 两套三节点实例均为固定摘要 RabbitMQ 4.3.4，每节点 2 CPU/1 GiB，客户端均为 PHP 8.4.26 和 php-amqplib 3.7.5。[实施](executor-03/environment.txt) · [审核](auditor-01/environment.txt) |
| 3 清晰实现与命令 | 五步入口用结构化 CLI 核对成员，PHP 独立记录协议回调与消息 ID。[入口](../run.sh) · [实现](../experiment.php) |
| 4 事前预期 | 两副本可选主并恢复消息进出，一副本在窗口内无正向确认和交付。[判据](../design.md#控制变量与判据) |
| 5 原始证据 | 四轮共 40 条已确认种子逐 ID 对账。两副本组四轮均获发布 ACK 并交付 seed-01。一副本组四轮握手成功，发布 10 秒无确认，消费得到 541。恢复后均读回五条种子及同一超时探针。[四轮比对](auditor-01/comparison.txt) |
| 6 原理分析 | 文档联系固定入口、Raft 多数派、交付与确认状态并解释超时未知。[原理](../README.md#原理分析) |
| 7 变量控制 | 固定初始 Leader A、三副本、存活入口 C、负载与窗口，只改变停止的节点数。恢复探针使用独立 ID。[审核](audit-01.md) |
| 8 适用边界 | 同宿主机保留数据的受控停机，Khepri 与队列可能同时受影响。未测选主耗时、永久丢盘及网络分区。[设计边界](../design.md#复跑与边界) |
| 9 独立静态审查 | 审核员逐项核对协议语义、变量、实现及文档，审核提交只增加审核材料和事件。[审核](audit-01.md) |
| 10 干净环境独立复跑 | 审核和实施容器 ID 完全不同，各自复位与停机恢复保持 ID 不变。统筹核验容器、网络、卷、监听和数据目录均清空。[启动前](auditor-01/preflight.txt) · [清理](auditor-01/cleanup.txt) |
| 11 工程迁移与面试 | 可通过队列 voter、Confirm 和实际交付排查服务状态，用稳定消息 ID 对账超时发布。[面试](../README.md#面试要点) |

两批调试的 CLI 解析错误和采集漏跑复位均保留诊断，正式四轮来自后续完整批次。[第一批](executor-01/diagnosis.md) · [第二批](executor-02/diagnosis.md)

sha256 17f4e1036e9dbaded6a76b08a91f469ab3ae8cfbbe6dbbe64bb113ce51fa1271
