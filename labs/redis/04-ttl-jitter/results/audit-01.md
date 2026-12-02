# Redis 04 · 独立审核报告

审核员 `redis-04-auditor` 于 2026-12-03（新加坡时间）审查预注册设计 `7227c99` 和实施提交 `1a9e9f3`，并独立执行空实例首跑和同实例反序复位。受测代码、镜像和 Redis 02 只读依赖均有摘要记录。[审核环境](auditor-01/environment.txt)

decision PASS

## 静态和原理核查

| 项目 | 核对结果 |
| --- | --- |
| 对照变量 | 两组复用同一固定种子的循环请求轨迹、512 个等长键、4 KiB 值、500 请求/秒、14 秒窗口、16 条连接和 256 个在途上限。相对到期均值为 6,000 ms，集中组一个时点，打散组有 512 个不同的时点，范围为 3,000–9,000 ms。用 Redis `TIME` 建立参考，逐键写入并读回绝对时点，确认赋期完成早于发压起点。独立重建请求与到期映射，摘要与四轮日志一致。[输入和赋期实现](../ttl_bench.py#L37) · [PEXPIREAT](https://redis.io/docs/latest/commands/pexpireat/) · [PEXPIRETIME](https://redis.io/docs/latest/commands/pexpiretime/) · [独立重算](auditor-01/verification.txt) |
| 回源和终态 | 每个请求先 GET，只有未命中才进入 4 并发、64 等待、10 ms 服务时长和 160 ms 截止的模拟回源。回源成功才用普通 SET 回填，采样结束后逐键核对值与 `PTTL=-1`。拒绝和超时均记作失败。[回源和读写实现](../../02-eviction-policy/bench.py#L214) · [回填核对](../ttl_bench.py#L130) · [Redis SET](https://redis.io/docs/latest/commands/set/) |
| 计量边界 | 回源实际到达时间按单调时钟分桶。应用请求的逐秒延迟和命中按计划时隙归属，聚合成功延迟从计划发起到完成，调度延迟和失败另列。Redis 计数在赋期完成后、读回最终值前取差，避免把核对请求计入正式窗口。逐秒计数和整个 14 秒臂闭合。[聚合和独立核对](../ttl_bench.py#L158) · [基准统计函数](../../02-eviction-policy/bench.py#L330) · [独立重算](auditor-01/verification.txt) |
| 运行入口与隔离 | 统一五步入口及状态探针齐备。独立核对 Compose 仅将 Redis 发布为 `127.0.0.1:13481→6379`，Redis 使用 tmpfs，客户端通过私有网络访问。Redis 02 代码以只读方式挂载。启停前校验本题容器和网络归属标签。[Compose 展开结果](auditor-01/compose-config.txt) · [入口](../run.sh) · [运行说明](../README.md#运行命令) |

## 独立复跑

审核实例 Redis `run_id` 为 `db032b4367f3b3136dfd31b6bb18ccef49ff3d8e`，作者为 `f6d821bb618853b943427498adb9ca250b3e1265`。审核两轮使用同一实例，复位后 DB0 为空。两轮的九个实验命令全部成功，作者和审核四轮的八个实验臂合计 56,000 个计划请求均有终态。每臂 512 个原始键到期、零淘汰、零 Redis 读写错误，最终 512 个原值均为永久键。[预检](auditor-01/preflight.txt) · [独立首轮](auditor-01/fresh.txt) · [独立复位](auditor-01/after-reset.txt) · [清理](auditor-01/cleanup.txt)

| 审核轮次 | 条件 | 实际回源峰值（次/秒） | 总回源尝试 | 队列峰值 | 回源失败 | 应用成功 P95 / P99（ms） |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 首跑 | 同时到期 | 500 | 764 | 64 | 252 | 59.519 / 146.493 |
| 首跑 | 打散到期 | 92 | 512 | 0 | 0 | 11.671 / 14.127 |
| 复位 | 打散到期 | 93 | 512 | 1 | 0 | 11.614 / 14.185 |
| 复位 | 同时到期 | 499 | 776 | 64 | 264 | 57.243 / 157.820 |

审核峰值比为 18.400% 和 18.637%，作者两轮均为 18.400%，四轮均低于预注册的 70% 工程比较线。四轮集中组失败 197–264 次，打散组均无失败。审核集中组拒绝 44 和 52 次，超时 208 和 212 次。审核打散组累计 512 次回源尝试且均成功，集中组有失败后再次访问带来的额外回源。14 秒采样窗内的计数全部闭合，审核四臂发压调度 P99 为 2.758–3.061 ms。[独立重算](auditor-01/verification.txt) · [作者首轮](executor-01/fresh.txt) · [作者复位](executor-01/after-reset.txt)

## 宿主机与取证边界

- 独立审核开始前项目容器、网络、卷和 13481 监听为空，结束后同样为空。审核期间的 36 份 Docker 快照和事件记录中只出现本题 Redis 项目。作者批次的实测快照记录了 Redis 的 13481 与 RabbitMQ 的 13656、13672 同时运行，作者结束时 RabbitMQ 仍在运行。这支持项目和端口并存。两批次的不同宿主机负载可以影响绝对延迟，结果适用于这个固定 14 秒单次到期、请求轨迹和回源容量模型。[审核快照](auditor-01/docker-ps.txt) · [审核清理](auditor-01/cleanup.txt) · [作者并行快照](executor-01/docker-ps.txt) · [作者清理](executor-01/cleanup.txt)
- 初次 Docker 事件模板的 `.ID` 字段返回解析错误，保留初次实时流与回查输出。复位期间以 `.Actor.ID` 从预检时点回放并续接实时流，随后再次独立回查。恢复的 18 条事件与回查逐条一致，覆盖受测实例启动到退出，实例容器 ID 与 `inspect` 一致，2 秒间隔快照也连续保留。首次重算使用了错误的作者事件字段顺序，保留首次输出，统一字段顺序后复核通过。[初次实时流](auditor-01/docker-events.txt) · [初次回查](auditor-01/docker-event-replay.txt) · [恢复后事件](auditor-01/docker-events-recovered.txt) · [最终回查](auditor-01/docker-event-replay-recovered.txt) · [首次重算](auditor-01/verification-initial.txt) · [最终重算](auditor-01/verification.txt)
