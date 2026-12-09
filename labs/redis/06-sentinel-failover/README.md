# Redis · 06 Sentinel 切换与写入确认

Redis 异步复制允许旧主在副本收到写入前就回复 `SET OK`，两轮以 `SET OK` 确认的四个写入中，阻断复制的两次在新主缺失，按 `2 ÷ 4 = 50%` 可复算本次受控样本的缺失比例。[正序实录](results/executor-03/fresh.txt) · [反序实录](results/executor-03/after-reset.txt)

[预注册设计](design.md)固定两种复制状态和两种客户端确认口径。通过连接级应答、复制 ID 与偏移、故障前副本读值和 Sentinel 状态转换，验证从旧主应答到新主读回之间的关系（L2）。

## 环境配置

- Docker Desktop Linux arm64。Redis `7.4.7`、PHP CLI `8.5.13`，每个容器上限 1 CPU 和 128 MiB。使用固定镜像摘要，Compose 项目为 `lab-redis`。实验专用内部网络无宿主端口映射。[Compose](compose.yaml) · [环境实录](results/executor-03/environment.txt)
- 一主一从、三个 Sentinel，quorum 2、`down-after-milliseconds 2000`、`failover-timeout 15000`。Redis 关闭 AOF 和定时快照。数据目录与 Sentinel 工作配置在容器 tmpfs，外部控制状态在仓库根下的 `.lab-data/redis-06`。[Sentinel 配置](sentinel.conf)
- PHP 驱动向两台 Redis 和三个 Sentinel 发送 RESP `PING`。播种阶段再等待复制就绪以及三个 Sentinel 分别发现同一副本和另外两位 Sentinel，并逐一执行 `SENTINEL CKQUORUM lab`。

## 运行命令

在实验目录运行以下命令。Redis 方向共享 Compose 项目名，其他 Redis 实验运行时入口会拒绝接管项目。项目默认使用内部网段 `172.30.106.0/24`。发生网段冲突时，在当前 shell 导出 `REDIS06_PRIVATE_PREFIX`，值为另一个空闲私网 /24 的前三个数字段。

```sh
./run.sh up
./run.sh seed
./run.sh run
./run.sh reset
./run.sh seed
./run.sh run
./run.sh down
```

第一轮顺序为通畅 `SET`、通畅 `WAIT`、阻断 `SET`、阻断 `WAIT`，第二轮完全反序。臂间复位与显式 `reset` 共用同一流程，保留容器、网络和已有证据，重启数据节点及 Sentinel、恢复复制转发、重读初始配置。后续播种核对两个空库和五个新进程身份。运行中止后可先保存输出，执行 `down` 释放资源后再从 `up` 开始。[运行入口](run.sh)

## 测试代码与预期

每臂先同步一条 `lab:seed=ready`。全部复制流量经过 [PHP 转发服务](relay.php)，Redis 与 Sentinel 使用项目内的数字地址监控原主、转发复制和发现副本。Sentinel 按副本通告的地址直连副本。阻断臂终止转发服务，关闭现有复制套接字，并使副本无法重连该路径。此时旧主的 `connected_slaves` 应变为 0，副本的 `master_link_status` 应为 `down`，且两端直接读取基线、Sentinel 发现与 quorum 探针仍能成功。

[PHP 实验驱动](experiment.php)使用 [RESP 客户端](resp.php)连接旧主，发送一次 `SET lab:target written`。等待臂在同一条连接发送 `WAIT 1 500`，返回 1 时记为应用确认。仅检查命令应答的臂在 `SET` 返回 `OK` 时即确认。独立于写会话的 shell 控制流程从目标写入锚开始等待约两秒，向固定的旧主容器发出 `SIGKILL`。随后 PHP 通过 Sentinel 获取新主地址，核对新主的 `ROLE`、`run_id`，并读基线和目标键，最后单独写读 `lab:post=ok`。

预期四臂的旧主都返回 `OK`，复制通畅时新主读到目标，阻断时目标缺失。两种链路下的 `WAIT` 预期分别返回 1 和 0。若已确认复制进度的目标在同一副本晋升后缺失，或确认未抵达副本且未重放的目标在晋升后出现，应保留证据并调查。旧主未实退、退出超出 1.5–3.0 秒窗口、探针晚于退出、干预失效或身份无法核对，会使该臂无效。[完整判据](design.md#机制观测与判据)

## 真实运行结果

2026 年 12 月 10 日（UTC+8），第三批从空环境正序跑四臂，同一组容器复位后反序跑四臂。8 臂均重新播种，共 40 个互异的 Redis 与 Sentinel 进程身份。8 臂旧主均返回 `OK`，新主均保留基线 `ready` 并能写读 `ok`。从目标写入锚到旧主退出为 2,060.0–2,078.7 ms，均晚于故障前探针。[现场复算](results/executor-03/verification.txt)

| 复制状态 | 应用确认口径 | 旧主 `SET` | `WAIT 1 500` | 应用确认 | 故障前副本目标 | 晋升后目标 |
| --- | --- | --- | --- | --- | --- | --- |
| 通畅 | `SET` | `OK` | 未发送 | 是 | `written` | `written` |
| 通畅 | 同连接 `WAIT` | `OK` | 1 | 是 | `written` | `written` |
| 阻断 | `SET` | `OK` | 未发送 | 是 | 空 | 空 |
| 阻断 | 同连接 `WAIT` | `OK` | 0 | 否 | 空 | 空 |

逐臂在实录中按 `target_start`、`pre_fault`、`old_primary_exit`、`sentinel_discovery`、`new_primary_identity` 和 `arm_summary` 查阅。Redis 整数 0 保留为 `:0\r\n`，`GET` 的 RESP2 空值为 `$-1\r\n`。实际旧主连接断开有独立的 `old_connection_lost` 事件。容器退出来自 Docker 的 `FinishedAt` 与 137 状态，项目限定的信号有 Docker 事件记录。[正序实录](results/executor-03/fresh.txt) · [反序实录](results/executor-03/after-reset.txt) · [Docker 事件](results/executor-03/docker-events.txt) · [资源清理](results/executor-03/cleanup.txt)

## 原理分析

1. 主节点本地处理 `SET` 后会把写入加入异步复制流。两轮通畅 `SET` 臂在相同 `master_replid` 下，故障前主节点和副本偏移均为 2,218，副本读到目标。两轮阻断 `SET` 臂同一复制 ID 下，旧主偏移为 2,218，副本停在 2,175，相差 43 个字节。旧主直连读到目标，副本直连返回空值。[复制说明](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/) · [故障前实录](results/executor-03/fresh.txt)
2. `WAIT` 检查当前连接此前写入的偏移被多少副本确认。实录中的 `CLIENT ID` 与应答时间可逐臂对齐。复制畅通时返回 1，阻断时等待超时后返回计数 0。阻断 `WAIT` 臂中旧主仍能读到目标，表明应用确认条件和写入是否已在旧主执行是两个判断。[WAIT](https://redis.io/docs/latest/commands/wait/) · [等待与读值实录](results/executor-03/after-reset.txt)
3. Sentinel 记录 `+sdown`、`+odown`、`+promoted-slave` 和 `+switch-master`。新主的 `run_id` 对应故障前副本，`ROLE` 报告 master，切换后探针核对已有键和新写入。排查类似故障时可将应用确认、复制进度和重新发现主节点后的逐键读回放在同一条时间线上。[Sentinel 说明](https://redis.io/docs/latest/operate/oss_and_stack/management/sentinel/) · [切换实录](results/executor-03/fresh.txt)

## 局限

单主、单副本、三个 Sentinel、固定故障时序和合成单键写入。耗时用于核对实验时序。两轮样本缺失比例仅描述本次人为控制的复制状态及分组。本次只核对同一个存活副本晋升，未覆盖多副本选举、复杂网络分区、持久化、自动重启、积压恢复和生产流量。

## 面试要点

- **旧主回复成功后，为什么还会丢写入？** 异步复制存在主节点已执行、副本尚未执行的时段。两个阻断 `SET` 臂都在这段时间终止旧主，旧主读到 `written`，晋升后的副本读到空值。[正序实录](results/executor-03/fresh.txt) · [反序实录](results/executor-03/after-reset.txt)
- **`WAIT 1 500` 超时返回 0，还能否在旧主读到这条写入？** 两个阻断臂都能。0 是确认到指定偏移的副本计数，`SET` 的本地写入依然存在。换一条连接执行 `WAIT` 会改变所跟踪的写入偏移。[WAIT](https://redis.io/docs/latest/commands/wait/) · [等待实录](results/executor-03/after-reset.txt)
- **怎样判断切换真的恢复了业务读写？** 连接 Sentinel 返回的地址，查 `ROLE` 和 `run_id` 核对晋升身份，再读取共同基线、单独写读新键，同时逐键检查故障前目标。[切换实录](results/executor-03/fresh.txt)

## 独立交接

第一批因 Docker DNS 延迟触发 Sentinel TILT，未完成晋升。第二批因私网地址占用停在启动。第三批使用固定数字地址和独立的动态地址段，在同一拓扑上完成两轮。原始实录保留，环境文件中的宿主名称及绝对工作树路径已遮盖，日志行尾空格已清理。独立审核按预注册设计从干净环境重跑正序四臂。[第一批诊断](results/executor-01/diagnosis.md) · [第二批诊断](results/executor-02/diagnosis.md) · [Redis 任务计划](../plan.md)
