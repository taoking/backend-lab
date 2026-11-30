# Redis 01 独立复跑

- 操作者 `redis-verifier-session`，2026-12-01（新加坡时间）。
- 隔离工作树以 detached HEAD `bdd7621` 开始，受审实现和设计与 `f8d6f3f` 一致。作者证据归档于 `39b336b`，复跑按 `bf3f684` 的[独立复跑判据](../review-01.md#独立复跑判据)执行。

decision PASS

## 环境、输入与隔离

Docker Desktop 29.4.2，Compose 5.1.3，Linux aarch64，Docker VM 10 CPU、8,321,712,128 B 内存。沿用固定 OCI 摘要的 Redis 7.4.7 Alpine 和 Python 3.12.12 Alpine。Redis 容器上限 1 CPU、256 MiB，Redis `io-threads=1`、延迟跟踪开启、RDB/AOF 关闭、`maxmemory=0`。两档启动均通过实际 Python 客户端 PING。启动前 Docker 运行列表、`lab-redis` 容器、网络、卷列表和 13479 监听为空。两档采样期间 Docker 容器启动记录均属于 `lab-redis`。同机其他进程及虚拟机调度仍可能影响尾延迟。[800 环境](800/environment.txt) · [800 初始化](800/fresh-setup.txt) · [400 环境](400/environment.txt) · [400 初始化](400/fresh-setup.txt)

| 背景计划请求/秒 | Redis `run_id` | 空库、输入与复位 |
| --- | --- | --- |
| 800 | `bcfddec6f994a2400d8b75395f0705e58be361d4` | 初始 `DBSIZE=0`；复位移除 3 键，`DBSIZE=0` 后重种；复位前后 ID 一致。[初始化](800/fresh-setup.txt) · [复位](800/reset-setup.txt) |
| 400 | `ba5e65fe82c435f1401243fd519013e5bda95f8d` | 初始 `DBSIZE=0`；复位移除 3 键，`DBSIZE=0` 后重种；复位前后 ID 一致。[初始化](400/fresh-setup.txt) · [复位](400/reset-setup.txt) |

两个 ID 均与作者的两个实例 ID 不同。两档各次种入都得到三个无 TTL 的字符串值，长度为 16 B、1,024 B、524,288 B。两档分别执行 `./run.sh up → status → seed → run → reset → status → seed → run → down`，400 档的两次运行使用 `./run.sh run 400`。800 档先下线，再启动 400 档。探针在两档均为 200 请求/秒，各批按空闲、小值、大值、大值、小值、空闲的顺序测量，每窗预热 2 秒、采样 6 秒。[800 原始输出](800/fresh-run.txt) · [400 原始输出](400/fresh-run.txt)

## 对照与判定

表格展示 16 B 探针的 RTT P99，单位 µs。两种执行顺序均按小值窗 → 大值窗呈现。

| 背景计划请求/秒、批次 | A→B | B→A | 空闲探针 P99 首 → 尾（µs） | run 退出 |
| --- | --- | --- | --- | --- |
| [800 空实例](800/fresh-run.txt) | 489.042 → 1,847.291（3.777 倍） | 657.500 → 2,720.334（4.137 倍） | 553.959 → 576.375 | 0 |
| [800 同实例复位](800/reset-run.txt) | 第 3 窗探针 1,183/1,200，配对无效 | 492.041 → 2,526.000（5.134 倍） | 473.292 → 654.042 | 2 |
| [400 空实例](400/fresh-run.txt) | 479.041 → 1,441.000（3.008 倍） | 465.125 → 1,387.125（2.982 倍） | 502.791 → 466.458 | 0 |
| [400 同实例复位](400/reset-run.txt) | 482.333 → 1,473.417（3.055 倍） | 470.833 → 1,432.583（3.043 倍） | 500.125 → 471.708 | 0 |

- **800 档复现有效配对方向。** 空实例两对和复位 B→A 一对均达到 1.5 倍及 +100 µs 门槛，三对增量为 1,358.249–2,062.834 µs，覆盖两种顺序。复位第 3 窗探针完成率为 98.58%，漏发中 14 次前一请求仍在途、3 次调度过期。该批退出 2，800 档跨两批的完整稳定性未证实。[800 空实例](800/fresh-run.txt) · [800 复位](800/reset-run.txt)
- **400 档在本次独立环境的两批中稳定复现。** 空实例和复位各有两个有效配对，增量为 922.000–991.084 µs，四对均达到两项门槛。作者的 400 档空实例仍有一个配对无效，独立结果只为本次的空实例和复位两批建立稳定性。[400 空实例](400/fresh-run.txt) · [400 复位](400/reset-run.txt) · [作者与审查记录](../review-01.md#作者数据复算)

## 计数复核和范围

独立 Python 复算读取本次四份运行日志的 JSON 记录。核对各窗计划数、完成率、错误、成功数乘返回值长度、两窗完成量差、Redis GET 次数及直方图次数。把直方图前后快照各自的累计计数还原为桶频数，再做差并重建累计分布，从达到 99% 的首个桶上界得到 Redis GET P99。客户端侧的 P99 来自程序已聚合的成功请求，日志没有逐请求时间戳。24 个窗和 8 个配对的计数及判定与程序相符，7 个有效配对都达到门槛。[复算输出](recomputed.txt)

在 800 档三个有效配对中，Redis GET 执行计时 P99 桶上界从 4 µs 变为 66–132 µs，背景 GET RTT P99 从 456.833–632.875 µs 变为 1,877.500–2,607.625 µs。在 400 档四个有效配对中，前者从 4 µs 变为 132 µs，后者从 427.416–469.250 µs 变为 1,439.583–1,595.958 µs。以 800 空实例首个配对为例，探针调度 P99 从 2,237.417 µs 变为 2,653.043 µs；6 秒内 Redis 输出从约 4.98 MB 变为 2.51 GB，服务端 CPU 用户态和系统态增量分别记录在每窗快照。Redis 和客户端 cgroup 在已记录区间内均无 CPU 节流。Redis 计时汇总两个流，探针 RTT 只跟踪 16 B 回复，样本与时间范围的差异使排队分段仍需单独测量。绝对分位、输出和 CPU 计数允许随实际完成量及环境波动。[复算输出](recomputed.txt) · [800 服务端 cgroup](800/end.txt) · [400 服务端 cgroup](400/end.txt)

两档都执行 `./run.sh down` 并确认退出 0，项目容器、网络、卷为空，`lsof` 退出 1 且无 13479 监听。清理后再次核对上述资源为空。[800 清理](800/cleanup.txt) · [400 清理](400/cleanup.txt)

## 实际检查

| 命令 | 结果 |
| --- | --- |
| `git status --short --branch`、`git diff --exit-code f8d6f3f -- labs/redis/_env/compose.yaml labs/redis/01-value-size-latency/{run.sh,bench.py,design.md}` | 起始工作树干净；设计与运行文件和受审版本一致，退出 0。 |
| `./run.sh up`、`status`、`seed`、`run`、`reset`、`down` | 两档初始化、复位和清理均退出 0，800 的两次 `run` 为 0/2，400 的两次 `run 400` 均为 0。 |
| Python 3 临时复算脚本读取本次运行日志与初始化记录 | 退出 0，核对新实例与输入，复算 24 窗、8 配对及直方图。 |
| `sh -n labs/redis/01-value-size-latency/run.sh`、Python `compile()` 解析 `bench.py`、`docker compose -f labs/redis/_env/compose.yaml config --quiet` | 均退出 0。 |
| `python3 -B -m unittest discover -s scripts -v` | 9 项通过。 |
| `python3 scripts/lab.py --base bdd7621`、`git diff --cached --check` | 事件追加与差异检查通过。 |
