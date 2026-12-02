# RabbitMQ 04 独立审核

2026-12-03（CST），独立审核员 `rabbitmq-04-auditor`，受审提交 `0d95836262778117cf0bd1884b97d0683e21b223`（设计冻结基线 `f661396`）。

decision PASS

## 静态审查

| 核对项 | 审核发现 |
| --- | --- |
| 变量控制与设计一致性 | 唯一自变量为每消费者 `basic_qos(0, $prefetch, false)`（`global=false`），三档对照分别为 `A=0`、`B=1`、`C=10`。三组串行运行于同一专用 vhost `prefetch-backlog` 下独立的 durable Quorum 队列（`q_prefetch_0`、`q_prefetch_1`、`q_prefetch_10`），绑定同一 durable direct 交换机 `lab04.work`。双消费者为独立 PHP CLI 进程、独立 TCP 连接与通道、手工确认 `no_ack=false`，分别固定模拟 `10 ms` 与 `100 ms` 耗时；每组均在 Broker `list_queues` 确认 `consumers == 2` 后才由独立发布者突发发送 200 条精确 `1024 B` 持久化消息并校验 200 条 Publisher Confirm（`nacks=0`、`returns=0`）。`design.md` 在 `f661396..0d95836` 间零修改。 [预注册设计](../design.md) · [PHP 实现](../experiment.php) · [编排脚本](../run.sh) |
| 代码可读性与依赖边界 | `run.sh` 五步入口（`up / seed / run / reset / down`）完整且带项目容器挂载冲突检测与退出信号清理（`trap cleanup_active EXIT`）；`experiment.php` 结构清晰、常量显式易改，未硬编码 PHP 小补丁号阻断（`composer.json` 约束 `php: ~8.4.0` 与 `php-amqplib: 3.7.5`）。共享 `labs/rabbitmq/_env/compose.yaml` 及前序实验目录未受触动。 [运行入口](../run.sh) · [依赖配置](../composer.json) · [覆盖配置](../compose.override.yaml) |
| 实时采样方案合理性 | `executor-03` 实测证实 RabbitMQ 4.3.4 默认 `collect_statistics_interval = 5000 ms` 导致 `list_queues` 遗漏短排空峰值；`executor-04` 改用 AMQP `queue.declare(passive=true)` 直读 Quorum Leader 实时 `messages_ready`/`consumers`，并配合 `rabbitmqctl list_channels` 过滤本 vhost 且 `consumer_count > 0` 的通道实时采集 `messages_unacknowledged`（三组串行且组前确认 `consumers=0`，不存在其他消费通道混入），同时在 `pre-*` 与 `post-*` 保留 `rabbitmqctl list_queues` 权威终态校验，逻辑自洽无隐藏干扰。 [第三批诊断](executor-03/diagnosis.md) · [PHP 采样函数](../experiment.php#L166-L187) |
| README 证据对齐与非阻断备注 | 逐项核对 `README.md` 表格、原理分析、面试要点及前序 `executor-01..03` 引用数值，与 `results/executor-04/` 及 `executor-03/fresh.txt` 原始 JSON 精确吻合，理论外推（高 RTT 拐点、消费者崩溃大批量重投）均明确标注适用边界。记录两项非阻断观测细节：（1）因每次循环含一次 `docker compose exec rabbitmqctl list_channels` 启动开销，实际采样步进约 `~600 ms`（首采落于发布后 `~650–700 ms`，已清晰捕获三组峰值与排空曲线）；（2）`README.md` 原理第 2 点估算快消费者约 `~12 ms/条`，按实测 `2456–2483 ms / 176 条` 实际均值为 `~14 ms/条`（不影响核心结论与量级判断）。 [实验说明](../README.md) · [作者首跑](executor-04/fresh.txt) · [作者复位](executor-04/after-reset.txt) |

## 干净环境独立复跑

- **容器隔离与复位一致性**：审核员新起容器 `67bde594d376...` 与实施者容器 `94f0e28bf121...` 完全不同，且镜像摘要、2 CPU、1 GiB 内存及 `127.0.0.1:13656/13672` 端口映射与设计一致；审核首跑与复位重跑前后容器 ID 保持不变。 [前置干净检查](auditor-01/preflight.txt) · [审核环境](auditor-01/environment.txt) · [独立首跑](auditor-01/fresh.txt) · [独立复位](auditor-01/after-reset.txt)
- **清理零残留**：`./run.sh down` 后核验 `lab-rabbitmq` 容器、网络、卷均为空，`.lab-data/prefetch-backlog` 目录已删除，`13656` 与 `13672` 端口无监听。 [清理核验](auditor-01/cleanup.txt)

| 组别（`prefetch`） | 轮次 | Broker `Ready` 峰值 | Broker `Unacked` 峰值（总 / 单通道） | 快 / 慢消费条数 | 快消费者空等尾长 | 整队排空总耗时 | 相对组 A 加速 |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: |
| A（`0`） | 作者首跑 | `0` | `162` / `96` | `100` / `100`（`50% / 50%`） | `9229.5 ms` | `10568.8 ms` | `1.00x` |
| A（`0`） | 作者复位 | `0` | `159` / `96` | `100` / `100`（`50% / 50%`） | `9248.9 ms` | `10513.3 ms` | `1.00x` |
| A（`0`） | 审核首跑 | `0` | `163` / `96` | `100` / `100`（`50% / 50%`） | `9280.0 ms` | `10582.6 ms` | `1.00x` |
| A（`0`） | 审核复位 | `0` | `163` / `96` | `100` / `100`（`50% / 50%`） | `9243.9 ms` | `10541.0 ms` | `1.00x` |
| B（`1`） | 作者首跑 | `189` | `2` / `1` | `176` / `24`（`88% / 12%`） | `60.1 ms` | `2542.9 ms` | `4.16x` |
| B（`1`） | 作者复位 | `189` | `2` / `1` | `176` / `24`（`88% / 12%`） | `82.3 ms` | `2538.5 ms` | `4.14x` |
| B（`1`） | 审核首跑 | `188` | `2` / `1` | `177` / `23`（`88.5% / 11.5%`） | `13.1 ms` | `2432.5 ms` | `4.35x` |
| B（`1`） | 审核复位 | `189` | `2` / `1` | `176` / `24`（`88% / 12%`） | `46.6 ms` | `2515.8 ms` | `4.19x` |
| C（`10`） | 作者首跑 | `170` | `20` / `10` | `170` / `30`（`85% / 15%`） | `911.3 ms` | `3175.9 ms` | `3.33x` |
| C（`10`） | 作者复位 | `170` | `20` / `10` | `170` / `30`（`85% / 15%`） | `955.7 ms` | `3189.6 ms` | `3.30x` |
| C（`10`） | 审核首跑 | `171` | `20` / `10` | `171` / `29`（`85.5% / 14.5%`） | `850.5 ms` | `3069.8 ms` | `3.45x` |
| C（`10`） | 审核复位 | `170` | `20` / `10` | `170` / `30`（`85% / 15%`） | `912.6 ms` | `3170.8 ms` | `3.32x` |

四轮全部满足全部确定性不变量：发布确认严格 200 条（`nacks=0`、`returns=0`）、快/慢唯一消息 ID 并集严格 200 且交集为 0（`overlap=0`、`missing=0`、`duplicates=0`）、组 B 全程总 `Unacked <= 2` 且单通道 `<= 1`、组 C 全程总 `Unacked <= 20` 且单通道 `<= 10`、组 A 出现大额未确认堆积（峰值 `159–163`，单通道 `96`）及超过 `9.2 s` 慢尾、排空后 `Ready == 0 / Unacked == 0 / Consumers == 0`，且四轮均稳定呈现 `B < C << A` 的耗时排序。 [四轮交叉比对](auditor-01/comparison.txt)

## 检查命令与结果

- `bash -n run.sh`、`php -l experiment.php`、`composer validate --no-interaction`、`composer check-platform-reqs` 与 `docker compose -f ../_env/compose.yaml -f compose.override.yaml -p lab-rabbitmq config --quiet` 均退出 0。
- `git diff --exit-code f661396..0d95836 -- labs/rabbitmq/04-prefetch-backlog/design.md` 与 `git diff --stat main -- labs/rabbitmq/_env labs/rabbitmq/01-queue-types labs/rabbitmq/02-publisher-routing labs/rabbitmq/03-retry-dead-letter` 均确认零改动。
- `./run.sh up`、`./run.sh seed`、`./run.sh run`、`./run.sh reset`、`./run.sh seed`、`./run.sh run`、`./run.sh down` 全部退出 0；前置与清理后项目容器/网络/卷、`.lab-data/prefetch-backlog` 与端口 `13656/13672` 均零残留。
- Python 四轮 JSON 解析与不变量比对脚本退出 0；`python3 scripts/lab.py --base 0d95836`、`python3 -m unittest discover -s scripts -p 'test_lab.py'` 与 `git diff --check` 均通过。
