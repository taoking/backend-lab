# PHP · 02 OPcache 发布后仍执行旧代码

关闭 OPcache 时间戳校验后，同一路径的磁盘文件原子替换为 v2，FPM 仍可命中内存中的 v1 编译结果，实测发布后第一次请求的目标条目命中数由 1 增至 2，即 `2 − 1 = 1` 次旧代码缓存命中。[首跑原始输出](results/executor-03/fresh.txt#L52)

[运行前设计](design.md)验证同路径发布何时生效。FPM 内的目标缓存条目、磁盘文件元数据和执行版本共同提供 L2 机制证据。

## 环境配置

[Compose 配置](compose.yaml)固定 Linux arm64 上的 PHP-FPM `8.4.28` 和 Nginx `1.30.8` 镜像摘要。宿主机需要 Docker Compose 和 `curl`。项目名为 `lab-php`，Nginx 仅发布 `127.0.0.1:13701`，FastCGI 监听位于容器网络，Nginx 关闭响应缓存。

每组 FPM 各有独立 master、一个静态 worker、独立内存缓存和独立 tmpfs，限制均为 1 CPU、256 MiB。Nginx 限制为 0.5 CPU、64 MiB。两组使用同一个绝对脚本路径 `/run/opcache-release/release.php`。共同固定启用内存 OPcache、关闭文件缓存和 JIT，并设置 `revalidate_freq=0`、`file_update_protection=0`。唯一变化的 FPM 配置是 `validate_timestamps`，基线 `unchecked=0`，对照 `checked=1`。[FPM 池](php-fpm.conf) · [OPcache 公共配置](opcache.ini) · [Nginx 路由](nginx.conf)

## 测试代码

[纯 PHP 客户端](experiment.php)按阶段向 Nginx 依次请求关闭组和开启组。[FPM 探针](probe.php)在同一个请求内先读取磁盘 mtime、SHA-256、inode 和目标脚本缓存条目，再用 `require` 执行绝对路径并复读条目。探针以同目录临时文件和 `rename()` 发布固定的 [v1](fixtures/v1.php) 和 [v2](fixtures/v2.php)。两个版本的 mtime 分别为 `1700000000`、`1700000060`，每组发布步骤和请求顺序相同。[路径和时间戳常量](fixtures.php)

每轮执行两次 v1 请求建立暖缓存，然后原子替换为 v2，发送发布后第一次执行请求，最后在两个 FPM 内分别显式失效并再次请求。运行日志包含 HTTP 方法、目标组、阶段、原始响应和命令退出码。`up` 经宿主机回环口探测两组，再用容器内 PHP 客户端核实实际 SAPI 和有效配置。

## 运行命令

```sh
cd labs/php/02-opcache-release
./run.sh up      # 启动并探测两组的 FPM HTTP 路径
./run.sh seed    # 在各自 tmpfs 安装同一 v1 文件
./run.sh run     # 暖缓存、原子替换、观测首个发布请求、失效后再测
./run.sh reset   # 使目标条目失效，删除发布文件，保留两组 FPM 进程
./run.sh seed
./run.sh run
./run.sh down    # 移除实验容器、网络和临时文件
```

再次开始一轮需先 `reset`，再 `seed`。出现意外结果时保留该轮命令和输出，随后用 `down` 释放资源。

## 预期现象

两组首次执行将 v1 加入内存缓存，第二次返回 v1 且目标条目 `hits` 增加。原子替换后，发布后第一次执行前的磁盘摘要和 mtime 均指向 v2。关闭组应继续返回 v1，目标条目再命中一次。开启组应返回 v2，并得到反映 v2 mtime 的新条目。最后显式失效，两组均应重新编译并执行 v2。

若确认组别配置、旧条目已暖缓存、磁盘为 v2 且期间 FPM 缓存未重启，关闭组首个请求执行 v2，或开启组首个请求仍执行 v1，原预期即被推翻。有效配置、暖缓存证据、磁盘版本或缓存隔离缺失时，该轮证据不足。

## 真实运行结果

2026-12-10 在 Docker Desktop Linux arm64、Docker Engine `29.4.2`、Compose `v5.1.3` 实跑。启动前的容器清单为空，宿主机 1 分钟负载为 `3.36`。空环境首跑与同实例复跑得到相同的版本和命中序列。两组容器 ID 分别以 `015069b96bf9` 和 `0fc626c907d8` 开头，两轮内各自的容器启动时间、master 和 worker PID、缓存启动时间与缓存重启计数均一致。[环境输出](results/executor-03/environment.txt) · [首跑](results/executor-03/fresh.txt) · [同实例复跑](results/executor-03/after-reset.txt)

| 观测点 | 关闭时间戳校验 | 开启时间戳校验 |
| --- | --- | --- |
| 首次与暖请求 | 均执行 v1，目标 `hits` 为 0 → 1 | 均执行 v1，目标 `hits` 为 0 → 1 |
| 发布后的磁盘 | v2，mtime `1700000060` | v2，mtime `1700000060` |
| 发布后第一个请求 | 执行 v1，目标 `hits` 为 1 → 2，条目缺少 `timestamp` 字段 | 执行 v2，目标 `hits` 为 1 → 0，`timestamp` 由 `1700000000` 变为 `1700000060` |
| 显式失效 | 回执 `true`，缓存可用性 `false` | 回执 `true`，缓存可用性 `false` |
| 失效后第一次请求 | 执行 v2，目标 `hits=0` | 执行 v2，目标 `hits=0`、`timestamp=1700000060` |

两组的磁盘检测均为 v1 摘要 `5feecaca…` → v2 摘要 `417c57ce…`，完整值保留于 JSON。第一次原子替换时两组 inode 都从 2 变为 3，复跑时该变化为 4 → 5。`reset` 后两组的磁盘元数据都为空，`opcache_is_script_cached()` 为 `false`，重新播种和执行返回 v1。最后移除了全部项目容器、网络和临时挂载，项目卷查询为空，`13701` 没有监听。[原始复位日志](results/executor-03/after-reset.txt) · [清理](results/executor-03/cleanup.txt)

批次 01 的两个探针均已就绪，随后采集 Nginx 容器信息时，Docker 模板因缺少 `Tmpfs` 键报错，流程在播种前停止。批次 02 得到了主对照数据，随后因脚本把显式失效后仍可枚举的统计条目误判为缓存有效而停止，输出也暴露了 PHP 诊断字符串的插值警告。批次 03 修正了采集模板、诊断字符串和判据，并完整实跑两轮。归档移除了行尾空白。[批次 01 环境](results/executor-01/environment.txt) · [批次 02 首跑](results/executor-02/fresh.txt) · [批次 03 首跑](results/executor-03/fresh.txt)

## 原理分析

两组执行的是各自 FPM 内同一个绝对路径。关闭时间戳校验时，该路径的暖缓存可直接提供已编译的 v1。开启校验并设置 `revalidate_freq=0` 时，访问会比较文件时间戳。mtime 相差 `1700000060 − 1700000000 = 60` 秒，开启组在同一次请求中丢弃旧缓存，重新编译并执行 v2。此时旧条目的一次命中变为新条目的零次命中，缓存时间戳对齐磁盘。PHP 脚本主动读取的 SHA-256 用于核对磁盘版本，OPcache 校验使用 mtime。[首跑原始输出](results/executor-03/fresh.txt) · [PHP OPcache 配置](https://www.php.net/manual/en/opcache.configuration.php#ini.opcache.validate-timestamps)

显式失效会标记旧缓存不可执行，旧条目统计仍可能出现在 `opcache_get_status(true)`。本实验中 `opcache_invalidate(TARGET, true)` 后，两组缓存的 `wasted_memory` 各增加 592 字节，等于各自目标条目的 `memory_consumption`。随后 `opcache_is_script_cached()` 都报告 `false`，下次执行重建 v2。该查询在开启组也会检查脚本时间戳，所以只在播种或失效后使用，发布后首次执行前仅取磁盘和状态快照。[失效实录](results/executor-03/fresh.txt) · [PHP 8.4.28 失效标记](https://github.com/php/php-src/blob/php-8.4.28/ext/opcache/ZendAccelerator.c#L1305-L1313) · [PHP 8.4.28 缓存可用性检查](https://github.com/php/php-src/blob/php-8.4.28/ext/opcache/zend_accelerator_module.c#L340-L362)

排查同路径发布仍返回旧代码时，可以对齐实际处理请求的 FPM、该 FPM 的有效 `validate_timestamps`、磁盘 mtime 和目标条目命中。发布策略若关闭时间戳校验，版本切换需要触及实际服务请求的内存缓存实例。本实验验证了由同一个 FPM 执行目标路径的强制失效。[配置与失效回执](results/executor-03/fresh.txt) · [PHP 显式失效文档](https://www.php.net/manual/en/function.opcache-invalidate.php)

## 局限

本实验限于 PHP-FPM 8.4.28 内存 OPcache、每个 master 一个 worker、两份小型合成脚本、固定 mtime 差和同路径原子替换。mtime 相同、非零校验周期、文件缓存、预加载、软链接切换、多副本并发发布和吞吐属于后续验证范围。复位清理的是发布文件与目标可用缓存，累计共享内存统计跨轮延续。

## 面试要点

- **同路径已是新文件，FPM 为什么还返回旧版本？** 暖缓存按路径提供已编译代码。关闭时间戳校验后，实测磁盘摘要已指向 v2，关闭组仍命中目标旧条目并执行 v1。[发布后请求](results/executor-03/fresh.txt#L52)
- **怎样判断开启校验后是重新编译？** 把返回的 v2 与首次访问前后的目标条目对齐。开启组的目标 `hits` 从 1 变为 0，缓存 mtime 切换到磁盘 v2 的值。[开启组样本](results/executor-03/fresh.txt#L55)
- **失效成功后条目仍然列出，怎样判断是否生效？** 查看同一 FPM 的缓存可用性，再核对下一次执行及条目重建。实测两个回执都为 `true`、可用性为 `false`，随后执行 v2 并生成新的零命中条目。[显式失效与下一次请求](results/executor-03/fresh.txt#L58)

## 独立交接

[PHP 方向计划](../plan.md)登记实施证据。独立审核按[运行前设计](design.md)从新实例执行 `up → seed → run → down`，并核对同实例复跑和资源清理。
