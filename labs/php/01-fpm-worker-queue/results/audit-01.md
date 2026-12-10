# PHP 01 独立审核

decision PASS

审核员 **php-01-auditor**，2026-12-10。受审实现为 `a6a7f978cca9158b0cd08dbd993e5481e1f5ddc3`，预注册设计为 `7623b7e`。按设计从新实例独立完成一次 `up → seed → run → down`，并从原始数据复算实施者的首跑及同实例复位重跑。[设计](../design.md) · [独立运行原始输出](auditor-01/replay.txt) · [独立复算](auditor-01/verification.txt)

## 变量控制与实现

- 两个业务池使用同一个 PHP-FPM、同一份 `work.php`、相同的 TCP backlog 64 和各自的状态监听，业务 worker 配额分别为 2 与 3。实测配置转储和 FPM master 的子进程核实了两池的 worker 数及各一个状态进程。Nginx 将业务转发到 `9000/9010`，将状态查询转发到 `9001/9011`。两个业务路由都使用同一 FastCGI 配置和 25 秒超时，重试关闭。两池依次接受同一批次的业务输入。[Compose](../compose.yaml) · [FPM 配置](../php-fpm.conf) · [Nginx 配置](../nginx.conf) · [实测配置与进程](auditor-01/environment.txt#L89)
- 两组都先校验空闲池、零当前队列和干净的闩锁文件，再由 `curl_multi` 并行发送两个慢请求。慢请求写入 PHP 入口事件，随后在共享锁上等待。客户端持有排他锁，确认两个不同 PID 已进入、状态页显示两个活跃 worker，才派发探针。探针直接记录 PHP 入口、出口及标记文件反映的门状态。同容器单调时钟、解锁前后顺序、请求 ID 和 HTTP 返回 PID 可以交叉核对。[客户端与断言](../experiment.php#L150) · [PHP 入口轨迹](../work.php#L19)
- 独立组的发起至放行标记耗时分别为 **3,004.837 ms** 和 **3,001.442 ms**，五个样本均落在各自窗口内，偏移约为 0.50 至 2.51 秒。三轮的六个窗口均达到 3 秒，所有业务响应为 HTTP 200。客户端同步读取状态，采样和 3 秒边界会随阻塞及调度漂移，本次以原始时间戳核定实际窗口。[独立运行](auditor-01/replay.txt#L90) · [三轮复算](auditor-01/verification.txt)

## L2 教学有效性

| 轮次 | worker | 占用期 active / idle / total | FPM 当前 / 历史最大队列 | Linux Recv-Q | 慢请求 PID → 探针 PID | 探针进入时门状态 | 进入 PHP 相对解锁起点 |
| --- | ---: | --- | --- | ---: | --- | --- | ---: |
| [作者首跑](executor-03/fresh.txt) | 2 | 2 / 0 / 2 | 1 / 1 | 1 | 7, 8 → 8 | 开 | +1.076 ms |
| [作者首跑](executor-03/fresh.txt) | 3 | 2 / 1 / 3 | 0 / 0 | 0 | 10, 11 → 9 | 关 | −3,001.864 ms |
| [作者复位](executor-03/after-reset.txt) | 2 | 2 / 0 / 2 | 1 / 1 | 1 | 7, 8 → 7 | 开 | +0.943 ms |
| [作者复位](executor-03/after-reset.txt) | 3 | 2 / 1 / 3 | 0 / 0 | 0 | 9, 11 → 10 | 关 | −3,008.974 ms |
| [独立复跑](auditor-01/replay.txt) | 2 | 2 / 0 / 2 | 1 / 1 | 1 | 7, 8 → 7 | 开 | +1.083 ms |
| [独立复跑](auditor-01/replay.txt) | 3 | 2 / 1 / 3 | 0 / 0 | 0 | 10, 11 → 9 | 关 | −3,000.984 ms |

每行占用期数据均对应五次采样。独立基线从原始 `/proc/net/tcp` 行核对 `00000000:2328`、状态 `0A` 和 `00000000:00000001` 的右半列，确认等待发生在 FPM 业务 TCP 监听队列。此时 FPM `accepted conn` 维持 4，排空后升至 5。Nginx 记录探针转发至业务端口 `9000`，上游连接耗时显示为 `0.000 s`，首包等待 `3.006 s`。PID 7 记录慢请求退出约 0.953 ms 后，由同一 PID 执行探针，放行标记已存在。独立状态页在积压期间持续返回，`max children reached` 仍为 0。[占用期采样](auditor-01/replay.txt#L91) · [放行与请求轨迹](auditor-01/replay.txt#L176) · [Nginx 日志](auditor-01/container-logs.txt#L17) · [FPM 状态配置](https://www.php.net/manual/en/install.fpm.configuration.php#pm.status-listen)

独立对照中 `00000000:2332` 的业务监听行五次均显示 `Recv-Q=0`，状态页对应两个活跃、一个空闲 worker。两条慢请求仍占用 PID 10、11 时，探针在第三个进程 PID 9 进入并退出 PHP，入口和出口都记录门关闭。探针 HTTP 完成早于放行标记约 2,987 ms。队列位置、worker 占用及放行顺序相互支持，满足 L2 门禁。半秒样本可能略过短暂积压，结论适用于设计中的静态池、固定输入、TCP 监听和实测版本。[对照状态与轨迹](auditor-01/replay.txt#L259) · [采样与时钟复算](auditor-01/verification.txt)

## 状态滞后与 reset

- 独立基线三条 HTTP 响应均结束后，第一组排空读数为 FPM `listen queue=1`、内核 `Recv-Q=0`、活跃数 0。约 **263.725 ms** 后的下一组样本两类当前队列均为 0，FPM 历史最大值仍为 1。作者两轮对应采样间隔为 259.011、261.704 ms。代码保留首个样本并每隔 250 ms 再取状态，只有活跃数、空闲数和两类当前队列均达到空闲条件才继续。PHP 8.4.28 的 master 在维护定时回调中取得 TCP 监听队列并刷新 scoreboard，解释了内核即时值与状态页在该阶段不同步。上述数字是观测间隔，实际刷新时刻位于采样之间。[独立排空原始记录](auditor-01/replay.txt#L177) · [排空代码](../experiment.php#L89) · [PHP 8.4.28 监听队列写入 scoreboard](https://github.com/php/php-src/blob/php-8.4.28/sapi/fpm/fpm/fpm_process_ctl.c#L339-L376) · [维护定时回调](https://github.com/php/php-src/blob/php-8.4.28/sapi/fpm/fpm/fpm_process_ctl.c#L485-L510)
- `reset` 在命令锁内先核对业务池排空，再删除两个池的 gate、release、trace 和状态目录，后续 `seed` 重新创建闩锁。作者复位前后两容器 ID、启动时间、worker PID 集合、业务 socket inode 均一致。两池 `accepted conn` 分别以 5 和 4 延续，2 worker 池的 `max listen queue` 延续为 1，当前队列归零。复位后的六个响应与闩锁时序再次符合判据。此次独立复跑遵循预注册单轮，reset 由静态审查与作者同实例记录核实。[reset 实现](../experiment.php#L264) · [作者复位实录](executor-03/after-reset.txt) · [跨轮复算](auditor-01/verification.txt)

## 运行与清理

- 正式独立复跑于 04:01:42–04:01:51 UTC 进行。Docker Desktop 4.72.0，Engine 29.4.2、Compose v5.1.3，Linux arm64，PHP-FPM 8.4.28、Nginx 1.30.8。镜像摘要、CPU 和内存配额均与设计一致。FPM、Nginx 新容器 ID 分别以 `eef47a1198a7`、`f0c0f396c705` 开头，作者首跑和复位中分别为 `8a2f29c3c596`、`257676a5b0ea`。宿主 1 分钟负载起止为 1.95、2.40，前后 Docker 容器清单均为空，全部窗口及进程顺序满足预注册条件。[独立环境](auditor-01/environment.txt) · [作者环境](executor-03/environment.txt) · [独立清理](auditor-01/cleanup.txt)
- 有两次仅执行 `up` 的前置启动检查。第一次的采集外壳把控制脚本置于标准输入，Compose 执行读取了剩余输入。改用独立命令参数并断开标准输入后，第二次在采集 Nginx 元数据时遇到模板字段缺失。两次均立即 `down` 并验证零残留，未进入 `seed` 或 `run`。表格采用随后完整新实例，复跑归档只去除行尾空白。[首次启动检查](auditor-01/preflight-only/replay.txt) · [第二次环境检查](auditor-01/inspect-only/environment.txt)
- 正式 `./run.sh up`、`./run.sh seed`、`./run.sh run`、`./run.sh down` 均退出 0。前后使用 Compose 项目标签核查容器、网络和卷，并用 `lsof -nP -iTCP:13700 -sTCP:LISTEN` 核对端口，结果均为空。状态存于随 FPM 容器删除的 tmpfs。Shell 语法检查 `sh -n ./run.sh`、两个 PHP 脚本的 `php -l`、`php-fpm -tt` 与 `nginx -T` 均通过。[正式复跑](auditor-01/replay.txt) · [语法与配置输出](auditor-01/environment.txt#L123) · [清理](auditor-01/cleanup.txt)
