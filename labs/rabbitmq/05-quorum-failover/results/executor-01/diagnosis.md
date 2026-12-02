# 实施第 1 批中止诊断

`up` 成功，AMQP 往返通过，A 组的五条种子消息均收到 ACK。随后 `seed` 轮询 RabbitMQ CLI 默认表格时，检查 Leader 的正则被列间混入的终端控制码干扰。人工检查同一容器的 `quorum_status --formatter json` 得到 A 为 Leader、B 和 C 为跟随者、三成员均为 voter，见 [诊断输出](diagnostic.txt)。

本批退出发生在任何节点停止前。[首跑日志](fresh.txt) 保留出错输出，[清理日志](cleanup.txt) 记录容器和数据释放。修复使用官方 JSON formatter 定位节点和 Raft 角色，再从新容器采第二批。
