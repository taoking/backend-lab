# 实施第 2 批首跑与复位缺失

本批全新实例的 A、B 组均执行完成。A 组故障中正向确认并消费一条，恢复后读回 A 组全部剩余的种子 ID。B 组的发布等待达到 10 秒期限，读操作收到 Broker `INTERNAL_ERROR`。恢复后 B 组读回五条种子和超时的故障探针。[首跑日志](fresh.txt)

采集脚本从 Bash 标准输入读取，而本批另一路 `docker compose exec` 环境采集命令沿用标准输入。脚本尾部复位段被该命令读取，故本批缺少同实例复位日志，即使采集命令返回 0 也不能登记完成。下一批从文件执行采集脚本，并使 Docker exec 的标准输入显式连接到 `/dev/null`。探针同时将库报告的 Broker 协议关闭单独记录为 `broker_protocol_close` 并输出回复码。[清理](cleanup.txt)
