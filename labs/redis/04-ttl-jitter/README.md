# Redis 04 · TTL 集中过期与回源峰值

本实验固定数据、访问轨迹和模拟回源容量，比较同一批缓存键同时到期与打散到期时的排队、失败和应用延迟。[预注册设计](design.md)

## 环境配置

[专用 Compose](compose.yaml) 固定 Redis 7.4.7 Alpine 与 Python 3.12.12 Alpine 的镜像摘要。项目为 `lab-redis`，Redis 只监听宿主机回环端口 `13481`，实验客户端通过 Compose 私有网络访问。Redis 限制为 1 CPU、256 MiB，客户端限制为 2 CPU、256 MiB。关闭 RDB/AOF 和内存淘汰，数据目录为 tmpfs。启动成功需同时满足 Compose 健康检查和 Python RESP 客户端的 `PING` 返回 `PONG`。同机容器的前后快照和启停事件用于解释共享资源的可能影响。

## 测试代码

[`ttl_bench.py`](ttl_bench.py) 从空库填充 512 个值长 4 KiB 的键。用固定随机种子生成一条循环访问轨迹，每秒 500 个计划请求，连续 14 秒，每臂共 7,000 个请求。读取 Redis `TIME` 建立参考时刻，用 `PEXPIREAT` 逐键设置到期，并逐键读回绝对到期时间。两组平均到期时刻均为第 6 秒，集中组全部同一时刻，打散组均匀覆盖第 3 到第 9 秒。[Redis PEXPIREAT](https://redis.io/docs/latest/commands/pexpireat/) · [Redis PEXPIRETIME](https://redis.io/docs/latest/commands/pexpiretime/)

Redis 02 的 [RESP2、回源模型与指标统计](../02-eviction-policy/bench.py) 通过容器内的只读挂载复用，运行日志记录依赖的 SHA-256。客户端固定 16 条缓存连接、最多 256 个应用请求在途。模拟回源同时处理 4 个请求，服务时长 10 ms，最多 64 个等待，排队和服务共享 160 ms 截止时间。缓存缺失且回源成功后执行普通 `SET` 回填，回填值不再到期。采样后逐键确认值和 TTL，每臂只观察一轮到期潮。[Redis SET](https://redis.io/docs/latest/commands/set/)

## 运行命令

在本实验目录执行。空实例先运行集中组，复位后反序。每个 `run` 都在两个条件间清空并重新填充同一批键。

```sh
./run.sh up
./run.sh status
./run.sh seed
./run.sh run
./run.sh reset
./run.sh status
./run.sh seed
./run.sh run reverse
./run.sh down
```

`down` 按实验归属标签核验容器和网络，只释放匹配本题的项目资源。在实验外用 `docker ps -a`、`docker network ls`、`docker volume ls` 的项目标签过滤，以及 `lsof -nP -iTCP:13481 -sTCP:LISTEN` 验证释放。

## 预期现象

集中失效可能造成短时间内的回源拥塞。观察逐秒实际进入回源的尝试数，比较打散组的峰值是否在集中组的 70% 以内。各组都需完成至少 99% 的计划投放，已投放请求均有终态，Redis 计数与客户端计数闭合，并观察到 512 次过期、零淘汰和完整回填。总回源量、应用成功请求延迟、失败和调度延迟分别记录。

## 真实运行结果

2026-12-03 新加坡时间，实施者 `redis-04-executor` 在 Docker 29.4.2、Compose 5.1.3、Linux aarch64 的环境完成首跑和反序复位重跑。两轮起始 DB0 均为空，同一 Redis `run_id` 为 `f6d821bb618853b943427498adb9ca250b3e1265`。四臂请求摘要相同，均投放并完成 7,000 个请求。每臂实际过期 512 个，淘汰为零，初始与最终键数均为 512，所有回填值一致且为永久键，Redis 与客户端计数闭合。[环境与被测文件摘要](results/executor-01/environment.txt) · [首跑](results/executor-01/fresh.txt) · [复位重跑](results/executor-01/after-reset.txt) · [输出重算](results/executor-01/verification.txt)

| 批次 | 条件 | 每秒回源峰值 | 总回源尝试 | 队列峰值 | 回源失败 | 成功 P95 / P99（ms） |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 首跑 | 同时到期 | 500 | 734 | 64 | 222（3.171%） | 27.193 / 156.546 |
| 首跑 | 打散到期 | 92 | 512 | 0 | 0 | 11.162 / 12.634 |
| 复位 | 打散到期 | 92 | 512 | 0 | 0 | 11.295 / 13.425 |
| 复位 | 同时到期 | 500 | 709 | 64 | 197（2.814%） | 31.101 / 157.925 |

两轮峰值比均为 18.4%，达到预注册的 70% 工程比较线。两轮集中组各有 40 次回源拒绝，其余失败是超时。集中组发压调度 P99 分别为 2.484 和 3.456 ms，打散组为 2.447 和 3.151 ms。回源峰值按实际进入回源的时间分桶，成功延迟从计划到达到完成计算，错误单独统计。[逐秒与全臂结果](results/executor-01/fresh.txt) · [反序结果](results/executor-01/after-reset.txt)

27 份 Docker 快照中有 25 份同时记录 Redis `13481` 与 RabbitMQ `13656`、`13672`，其余两份在 Redis 启动前。实时与事后回查的 18 条容器启停事件一致，均属于本实验项目。RabbitMQ 容器在结束快照仍运行。Redis 的容器、网络、卷和监听端口均已释放。[共同运行快照](results/executor-01/docker-ps.txt) · [实时事件](results/executor-01/docker-events.txt) · [事件回查](results/executor-01/docker-event-replay.txt) · [清理](results/executor-01/cleanup.txt)

## 原理分析

同步到期把第一轮过期访问压到同一秒，500 次尝试超过四个服务位、每次 10 ms 对应的名义处理上限。等待位达到 64 后发生拒绝，其余有些请求超过 160 ms 截止。失败的请求没有回填，固定轨迹稍后再次访问这些键，并触发后续回源。因此集中组有 512 个不同键过期，却有 734 或 709 次回源尝试。打散后，两轮各有 512 次回源，队列峰值为零。这说明到期分布在本例中同时改变回源尖峰和总回源量。[首跑](results/executor-01/fresh.txt) · [复位重跑](results/executor-01/after-reset.txt)

本实验固定单 Redis、循环访问和模拟回源容量。共同运行快照证明两项目与端口并存，共享 Docker 虚拟机和客户端调度仍会影响绝对延迟。14 秒窗口只覆盖单次到期与恢复。持续应用不同 TTL、热点权重、真实数据源容量和跨轮行为需要相应的实际请求轨迹重新验证。

## 面试要点

- **什么时候 TTL 抖动值得用？** 批量预热和统一 TTL 让大量键同时失效时，比较打散前后的实际回源峰值。本题两轮均为 500 降至 92 次/秒。[输出重算](results/executor-01/verification.txt)
- **为什么过期键数等于 512，回源却更多？** 未命中后的拒绝或超时没有完成回填，同一键下一次访问仍能再次触发回源。[集中组计数](results/executor-01/fresh.txt)
- **成功 P99 可以单独用来判断吗？** 同时看拒绝、超时和投放时序。集中组成功 P99 约 157 ms，两轮还有 222 次和 197 次失败。[首跑](results/executor-01/fresh.txt) · [复位重跑](results/executor-01/after-reset.txt)

## 独立交接

实施者为 `redis-04-executor`。记录包括环境、空实例首跑、同实例反序复位、全窗 Docker 证据和清理。重新执行以上步骤时记录新的实例标识、路径内只读依赖摘要、每秒实际回源计数、累计计数与 Redis 统计，以及其他项目实际状态。[实施日志](results/executor-01/environment.txt) · [重算结果](results/executor-01/verification.txt)
