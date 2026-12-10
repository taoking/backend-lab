# PHP 02 独立审核

审核员 `php-02-auditor`，2026-12-10（UTC+8）。预注册设计 `a05b179`，受审实现 `826bc976a1a8114b7096d8061c9b07a1900c5b54`。按设计从新的 Compose 实例执行一轮 `up → seed → run → down`，复位通过静态审查与作者原始记录核验。[设计](../design.md) · [环境](auditor-01/environment.txt) · [复跑](auditor-01/replay.txt)

decision PASS

## 静态审查

- Compose 固定镜像摘要、CPU、内存和共享配置。两组各有独立的 FPM master、静态单 worker 和 `/run/opcache-release` tmpfs，唯一配置干预为进程启动参数 `opcache.validate_timestamps`。Nginx 对两条固定路由分别转发，关闭 FastCGI 响应缓存和上游失败重试。脚本提供完整五步入口，PHP CLI 客户端只负责按同一顺序驱动两个 FPM 的 HTTP 请求。[Compose](../compose.yaml) · [FPM 池](../php-fpm.conf) · [OPcache 配置](../opcache.ini) · [Nginx](../nginx.conf) · [入口](../run.sh) · [请求顺序](../experiment.php#L16)
- v1 和 v2 都在目标同目录写入临时文件，先设置 mtime，再通过 `rename()` 原子替换固定的绝对路径。执行请求在 `require` 前清除 PHP stat/realpath 缓存，再读磁盘 mtime、SHA-256、inode 和目标缓存快照。`opcache.enable_file_override=0`，发布及发布后的首个执行请求均没有先调用可能校验目标时间戳的 `opcache_is_script_cached()`。SHA-256 用来辨认磁盘版本，时间戳用于 OPcache 的校验。[发布与采样实现](../probe.php#L16) · [有效配置](../opcache.ini) · [PHP 8.4.28 时间戳检查](https://github.com/php/php-src/blob/php-8.4.28/ext/opcache/ZendAccelerator.c#L1084-L1126) · [PHP 配置说明](https://www.php.net/manual/en/opcache.configuration.php#ini.opcache.validate-timestamps)
- `reset` 在 FPM 内先强制失效目标再删除发布文件，保留 master。状态列表可能继续列举旧条目，`opcache_is_script_cached()` 检查条目可用性。PHP 8.4.28 实现将被丢弃的缓存标记为 `corrupted`，清零内部时间戳，并将旧条目内存计入 `wasted_memory`。源码用于解释实测状态变化，本轮的机制证据来自 FPM 输出。[复位和可用性取样](../probe.php#L109) · [失效实现](https://github.com/php/php-src/blob/php-8.4.28/ext/opcache/ZendAccelerator.c#L1305-L1313) · [可用性检查实现](https://github.com/php/php-src/blob/php-8.4.28/ext/opcache/zend_accelerator_module.c#L340-L362)

## 干净环境与独立实测

12:19 启动前运行容器清单为空，项目容器、网络和卷均无残留，`13701` 无 TCP 监听。Docker Engine `29.4.2`、Compose `v5.1.3`、Linux arm64，宿主机初始一分钟负载为 `1.95`。容器实测 PHP-FPM 和 OPcache 均为 `8.4.28`，Nginx 为 `1.30.8`，只有 Nginx 发布 `127.0.0.1:13701`。本题验证确定性状态转换。[环境与版本](auditor-01/environment.txt)

| 分组 | 审核 FPM hostname | 作者 FPM hostname | 审核 tmpfs 设备号 |
| --- | --- | --- | --- |
| `unchecked` | `acc77c14971c` | `015069b96bf9` | `0:90` |
| `checked` | `3f6f93e68a66` | `0fc626c907d8` | `0:91` |

各组 JSON hostname 与各自 Docker 容器 ID 对齐。审核组两边的 master/worker PID 都是 `1/7`，OPcache 起始时间都是 `1796876349`，这些 PID 和秒级时间可在独立容器内重合。每组从就绪到最终访问的身份保持一致，`last_restart_time` 和三项缓存重启计数均为 `0`。16 份 HTTP 样本全为 `200`，各样本的 `fpm-fcgi`、固定路径、启用内存缓存、关闭文件缓存与 JIT、`revalidate_freq=0`、`file_update_protection=0` 均符合设计，仅 `validate_timestamps` 为 `0/1`。[容器与挂载](auditor-01/environment.txt#L43) · [独立复跑](auditor-01/replay.txt) · [访问顺序](auditor-01/container-logs.txt)

| FPM 观测 | 关闭时间戳校验 | 开启时间戳校验 |
| --- | --- | --- |
| 首次执行与暖请求 | v1 → v1，目标 `hits` 由 0 到 1 | v1 → v1，目标 `hits` 由 0 到 1，缓存 mtime `1700000000` |
| 原子替换 | 磁盘 mtime `1700000000 → 1700000060`，inode `2 → 3`，发布动作前后目标缓存条目相同 | 磁盘和条目变化同左 |
| 发布后首次执行 | 磁盘确认为 v2，执行 v1，`hits` 由 1 到 2，缓存条目无 `timestamp` | 磁盘确认为 v2，执行 v2，`hits` 由 1 到 0，缓存 mtime `1700000000 → 1700000060` |
| 强制失效 | 回执 `true`，可用性 `false`，`wasted_memory` 由 0 到 592 B | 回执 `true`，可用性 `false`，`wasted_memory` 由 592 到 1,184 B |
| 失效后首次执行 | v2，重建目标缓存，`hits=0` | v2，重建目标缓存，`hits=0`，缓存 mtime `1700000060` |

两组发布后的磁盘 SHA-256 均与 v2 固定文件吻合，且第一次发布后执行之前各自仍有一次 v1 暖命中。强制失效后状态快照在两组都仍列出旧统计。每组丢弃的 592 B 等于旧目标条目的 `memory_consumption`，下一次请求的 v2 与新零命中条目证明失效生效。[原始发布](auditor-01/replay.txt#L46) · [首个发布请求](auditor-01/replay.txt#L52) · [失效前后](auditor-01/replay.txt#L58) · [SHA-256 与逐组复算](auditor-01/verification.txt)

## 作者首跑与同实例复位核验

Python 逐组重算作者批次 03 的两份 HTTP JSON 记录和审核记录，比较有效配置、路径、文件摘要、mtime、inode、身份、目标命中、执行版本及失效。作者 `reset` 返回 `invalidate_return=true`、`removed=true`、`is_script_cached=false`，磁盘变为 `null`。随后重新播种，从 v1 和 `hits=0` 开始。两轮组内的容器 hostname、master/worker、缓存起始时间与重启计数一致，复位后发布的 inode 从 4 换到 5，三轮主对照和强制失效的结论相同。[作者首跑](executor-03/fresh.txt) · [作者复位](executor-03/after-reset.txt#L1) · [复算输出](auditor-01/verification.txt)

## 教学有效性

达到 L2。两组从同样的一次目标暖命中出发，同路径发布后在首次执行前均已证明磁盘为 v2，FPM 与缓存身份稳定。基线旧条目 `2 − 1 = 1` 次新增命中解释了 v1，开启组同次访问得到 v2、新时间戳和新条目的零命中。把执行版本、磁盘身份和内部状态对齐，能够判别时间戳检查何时使旧编译结果失效。配置错误、暖命中缺失和缓存实例变化各有独立读数判别。结论限于 PHP-FPM 8.4.28 内存缓存和固定 mtime 差的同路径发布。[实验局限](../README.md#局限)

## 清理与检查

- `./run.sh up`、`seed`、`run`、`down` 均退出 `0`。原始日志仅去除行尾空白。[复跑](auditor-01/replay.txt) · [清理](auditor-01/cleanup.txt)
- `docker compose … ps -a` 和按项目标签查询容器、网络、卷均为空。项目容器及其 tmpfs 已释放。`lsof -nP -iTCP:13701 -sTCP:LISTEN` 退出 `1` 且无输出。[清理](auditor-01/cleanup.txt)
- Python 独立复算 48 个 HTTP JSON 样本通过。`python3 scripts/lab.py --base 826bc97` 与 `git diff --check` 均退出 `0`。[复算输出](auditor-01/verification.txt)
