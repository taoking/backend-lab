# RabbitMQ 01 独立审核

2026-12-02，审核员 `rabbitmq-01-auditor`，受审提交 `607de575727bd4425f505042b5978806be9de0b9`。

decision PASS

## 实现核对

| 核对项 | 审核发现 |
| --- | --- |
| 环境与对照 | RabbitMQ 4.3.4 镜像摘要、2 CPU、1 GiB、回环端口和独立 vhost 符合设计。新实例中普通策略与操作员策略均为空。核对已安装的 4 个包的版本及源码引用，与 Composer 锁文件一致。三组以队列类型区分，Stream 的两个订阅按设计指定 `first`。[设计](../design.md) · [环境](auditor-02/environment.txt) · [复核](auditor-02/comparison.txt) |
| 发布与消费时序 | 三组使用相同的 100 个持久化消息、默认交换机、Mandatory 与 Confirm，脚本检查确认 ID、NACK、Return。A、B 使用独立 PHP 进程，各自创建 TCP 连接、同步注册订阅并逐条 ACK。A 完成取消订阅及通道关闭，再执行适用的 Broker 检查和 B 订阅。B 的 5 秒窗口从订阅成功后开始，Stream 收满仍继续等待。[PHP 实现](../experiment.php) · [运行入口](../run.sh) |
| 失败记录与恢复 | 实施首批 Quorum 的 A 已 ACK，首次队列查询仍为 100/0，稍后查询 0/0。记录足以确定计数在两次查询间变化。修订采用最多 10 次有效采样，每次查询上限 5 秒，采样间隔等待 1 秒，只有返回 0/0 才会启动 B。查询或解析异常退出。预注册的终值和观测顺序保持一致。[实施批次 01 诊断](executor-01/diagnosis.md) · [运行入口](../run.sh) |
| 结论和范围 | Classic 与 Quorum 确认后移出待处理状态。Stream 的 AMQP 0-9-1 ACK 提供订阅信用，仍处于保留窗口的数据可由新订阅指定偏移读回。实验证据覆盖单节点的可消费性及本次重读，磁盘回收、复制可用性及吞吐留待单独验证。[实验说明](../README.md) · [RabbitMQ 确认](https://www.rabbitmq.com/docs/confirms) · [RabbitMQ Streams](https://www.rabbitmq.com/docs/streams#consuming) |

## 独立复跑

独立批次 02 使用新容器 `b88fafe53869f`，与实施批次 02 的 `4a28cb979e7a` 不同。独立复位前后容器 ID 一致，清空队列后再次发布。四轮共复核 1,200 条发布确认，所有组三种队列的 A 均 ACK 100 条，无 NACK、Return、载荷不匹配或重投标志，四轮每组三种队列的 B 均成功建立订阅并完成 5 秒观察。[启动前检查](auditor-02/preflight.txt) · [启动](auditor-02/up.txt) · [首跑](auditor-02/fresh.txt) · [复位重跑](auditor-02/after-reset.txt) · [四轮核对](auditor-02/comparison.txt)

| 队列 | A 接收 / ACK | B 接收 / ACK | A 后的 Broker 样本（ready / unacked） |
| --- | --- | --- | --- |
| Classic | 100 / 100 | 0 / 0 | 四轮均首笔 0 / 0 |
| Quorum | 100 / 100 | 0 / 0 | 四轮均先三笔 100 / 0，第四笔 0 / 0 |
| Stream | 100 / 100 | 100 / 100 | A、B 均按顺序读到 001–100，B 使用 `first` |

独立批次 01 的采集包装通过标准输入向 Bash 传入脚本，辅助 `docker compose exec` 继承了这一路输入。该批停在环境核对，已执行清理，仅保留作诊断。批次 02 改用 `bash -c` 并关闭辅助 Docker 命令的标准输入，完整保存两轮及清理记录。文本归档只去除了 Compose 进度行的行尾空白。[批次 01 环境](auditor-01/environment.txt) · [批次 01 清理](auditor-01/cleanup.txt) · [批次 02 清理](auditor-02/cleanup.txt)

## 检查命令与结果

- `php -l experiment.php` 与 `bash -n run.sh` 均通过。
- `composer validate --no-check-publish` 退出 0，提示精确版本约束。`composer check-platform-reqs` 确认 PHP、mbstring 和 sockets 均满足要求。
- `docker compose -f ../_env/compose.yaml -p lab-rabbitmq config --quiet` 退出 0。
- `./run.sh up`、`./run.sh seed`、`./run.sh run`、`./run.sh reset`、`./run.sh seed`、`./run.sh run`、`./run.sh down` 在独立批次 02 依次退出 0。清理后项目容器、网络、卷和绑定数据目录均为空，13656 与 13672 无监听。
- 四轮 JSON 原始输出独立比对通过，确认证据 ID、计数、订阅参数、ACK、窗口和采样顺序。[比对输出](auditor-02/comparison.txt)
- 从仓库根目录运行 `python3 -m unittest discover -s scripts -p 'test_*.py'`，10 项通过。`python3 scripts/lab.py --base 607de575` 退出 0，本题状态为 `AUDITED`。
