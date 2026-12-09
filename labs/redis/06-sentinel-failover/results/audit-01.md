# Redis 06 · 独立审核

decision PASS

2026 年 12 月 10 日（UTC+8），审核员 `redis-06-auditor`。受审实现 `7cd6125`，预注册设计 `ba01c15`。设计、实施和本次审核分别由 `redis-06-owner`、`redis-06-executor` 和 `redis-06-auditor` 完成。[预注册设计](../design.md) · [实验 README](../README.md)

## 独立复跑

从全新 Compose 环境执行一次正序四臂。Docker Desktop Linux arm64，Redis 7.4.7、PHP CLI 8.5.13、固定镜像摘要。沿用默认 `172.30.106.0/24` 私网，七个容器均为 1 CPU、128 MiB，未发布宿主端口。开跑前项目容器、网络、卷及专用数据目录为空。开始至清理记录了 50 个属于本项目的 Docker 容器启动和退出事件，未出现其他项目事件。宿主机运行负载在前后分别记录，所有组均满足预注册故障时序。[环境](auditor-01/environment.txt) · [容器活动](auditor-01/container-activity.txt) · [清理](auditor-01/cleanup.txt)

| 复制与确认条件 | 旧主应答 | 应用确认 | 故障前主／从偏移 | 故障前副本目标 | 晋升后目标 | 写入锚至旧主退出 |
| --- | --- | --- | --- | --- | --- | --- |
| 通畅，SET | `OK` | 是 | 2218／2218 | `written` | `written` | 2064.416 ms |
| 通畅，同连接 WAIT | `OK`，`1` | 是 | 2255／2255 | `written` | `written` | 2055.674 ms |
| 阻断，SET | `OK` | 是 | 2218／2175 | RESP 空值 | RESP 空值 | 2064.029 ms |
| 阻断，同连接 WAIT | `OK`，`0` | 否 | 2255／2175 | RESP 空值 | RESP 空值 | 2062.163 ms |

从 PHP 原始命令与应答、Docker 事件和 Sentinel 日志复算作者正序 4 臂、反序 4 臂以及本次 4 臂，各条件的应用确认、目标去留、基线和新写入一致。审核的 20 个 Redis `run_id` 与 Sentinel `MYID` 和作者的 40 个互不重叠，审核与作者的七个容器 ID 也互不重叠。作者两个无效启动批次保留，正式对照采用第三批。[独立复跑](auditor-01/replay.txt) · [逐臂复算](auditor-01/verification.txt) · [作者正序](executor-03/fresh.txt) · [作者反序](executor-03/after-reset.txt) · [TILT 批次](executor-01/diagnosis.md) · [地址冲突批次](executor-02/diagnosis.md)

## 静态审查与教学有效性

- **初态与隔离**。每臂先查两端 `DBSIZE=0`、主从 `ROLE` 和已同步的 `lab:seed=ready`，再核对三个 Sentinel 的相互发现、唯一副本、原主身份和 `CKQUORUM`。复位重新加载初始角色与 Sentinel 配置，Redis 临时目录和进程标识随之更新。五步入口完整，实施者的反序复位证据和审核的臂间复位都显示重新播种。转发器是副本唯一的复制路径。在阻断臂退出后至旧主终止前，审核的 Docker 记录无转发器重启，客户端直读和三个 Sentinel 的旧主地址查询、quorum 探针仍成功。[编排](../compose.yaml) · [入口与复位](../run.sh#L47) · [播种检查](../experiment.php#L134) · [干预检查](../experiment.php#L198) · [Docker 事件](auditor-01/docker-events.txt)
- **复制机制**。目标写入前两端均读到基线、目标均为空。通畅臂故障前主连接数为 1、副本链路 `up`，同一复制 ID 下两端的复制偏移齐平。阻断臂主连接数为 0、副本链路 `down`，副本保留 2175，旧主已经推进至 2218 或 2255。两类阻断臂的旧主都读到 `written`，副本和晋升后的新主都收到 `$-1\r\n`。偏移按同一复制 ID 和匹配探针时点解读，目标键读值直接核对复制是否抵达。两类通畅臂都保留目标，说明此处的复制链路状态解释了数据结果。[复算](auditor-01/verification.txt) · [原始读值](auditor-01/replay.txt) · [Redis 复制](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)
- **应用确认**。同一 `Resp` 对象在 `CLIENT ID` 前后读数一致的情况下发出 `SET`，仅在 WAIT 臂继续发出 `WAIT 1 500`。原始 RESP 记录区分整数 `:1\r\n`、`:0\r\n`、GET 空值 `$-1\r\n` 和随后旧主连接断开。两个阻断臂最终都缺目标，`SET` 组仍确认成功，`WAIT` 组收到 0 并判为未确认。这对照解释了为什么确认规则能改变应用报告的状态，同时旧主本地执行的结果仍能读到。[写入驱动](../experiment.php#L269) · [RESP 解析](../resp.php#L46) · [原始协议与断开](auditor-01/replay.txt) · [WAIT 语义](https://redis.io/docs/latest/commands/wait/)
- **故障及晋升**。控制器和 PHP 写会话使用同一写入锚，四臂的 `SET`、适用的 `WAIT` 和探针均在退出前完成。以 Docker `FinishedAt` 独立重算，四组落在预设 1.5–3.0 秒内，探针至少早于退出 1,434 ms。Docker 对旧主四次记录信号 9、退出 137 且非 OOM，对转发器两次记录对应的终止。每臂在 Sentinel 日志找到 `+sdown`、`+odown`、`+promoted-slave` 和 `+switch-master`，结果与客户端发现的地址、新主的 `ROLE master` 及原副本 `run_id` 一致。四组新主都读到基线 `ready`，随后写读 `lab:post=ok`，没有重放目标键。[独立终止入口](../run.sh#L62) · [退出和发现代码](../experiment.php#L222) · [Sentinel 和新主读写实录](auditor-01/replay.txt) · [Docker 生命周期](auditor-01/docker-events.txt)

**教学有效性通过（L2）。** 复制连接状态及偏移证明干预生效，逐键证据和真实晋升同时检验了目标是否从旧主走到新主。若 `WAIT=1` 且原副本晋升后目标缺失，或阻断臂中同一副本在目标未抵达、无重放时却读到目标，都会与本实验判据冲突。本轮未遇到这些反例。结论限于单主、单副本与三个 Sentinel 的受控拓扑。客户端发现函数在单个 Sentinel 抛出传输异常后会从第一节点开始重试，故本实验中的管理路径可用是结论条件，单个 Sentinel 故障下的客户端发现行为未验证。绝对偏移和时序耗时用于定位此次现场。[判据](../design.md#机制观测与判据) · [客户端发现实现](../experiment.php#L249)

## 检查与资源释放

| 命令或检查 | 结果 |
| --- | --- |
| `./run.sh up`、`./run.sh seed`、`./run.sh run`、`./run.sh down` | 均退出 0。审核为全新环境正序一轮，显式 `reset` 查源码及作者反序实录 |
| `sh -n run.sh`、容器内 `php -l /lab/{experiment,relay,resp}.php`（逐个文件） | 全部通过 |
| `git diff --exit-code ba01c15..7cd6125 -- design.md`（本题目录） | 预注册设计无差异 |
| Python 3 独立复算原始日志 | 审核 4 臂和作者 8 臂全部吻合，容器和进程身份互异，清理事件在采样范围之外 |
| `python3 scripts/lab.py`、`python3 scripts/lab.py --base 7cd6125`、`git diff --check` | 均退出 0。Redis 06 为 `AUDITED`，原有 29 道签收题通过检查 |
| `docker ps -a`、`docker network ls`、`docker volume ls`（按 `lab-redis` 标签过滤）、专用目录检查 | 容器、网络、卷及 `.lab-data/redis-06` 均无残留 |
| `lsof -nP -iTCP:13400-13499 -sTCP:LISTEN`、`lsof -nP -iUDP:13400-13499`、本题宿主进程匹配检查 | 无匹配，均退出 1 |

控制器触发的主节点与转发器终止均在采样范围内。最后一次晋升之后，`down` 期间的 PHP 客户端还收到一次信号 9，随后容器被删除。原始日志的行尾空白已清理，工作树绝对路径已替换为占位符。[复算](auditor-01/verification.txt) · [清理原始输出](auditor-01/cleanup.txt)
