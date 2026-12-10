# 02 OPcache 发布后仍执行旧代码 · 运行前设计

按用户确认的纯 PHP 路线，在 01 签收后验证同路径发布更新何时在 PHP-FPM 中生效。深度 L2，通过同一 FPM SAPI 的实时配置、目标脚本缓存条目、文件元数据和返回的编译版本建立因果链。

## 固定环境和分组

- PHP-FPM `8.4.28`，`php:8.4.28-fpm-bookworm@sha256:e4b1eec29a5be22428aa93fb43da75a0e39006e403da0c3e93631dde92f067df`，Linux arm64。Nginx `1.30.8`，`nginx:1.30.8-alpine@sha256:8eb04fe3b385090e9aa02961f77398ad09b6bf33ab07f6669a5bb7acce22c0d3`。
- Compose 项目 `lab-php`，仅 Nginx 绑定 `127.0.0.1:13701`。两组各用独立 FPM master 和独立内存缓存，各有一个静态 worker，使用相同镜像、绝对脚本路径和资源上限，每个 FPM 为 1 CPU、256 MiB，Nginx 为 0.5 CPU、64 MiB。业务监听留在容器网络内。测试文件存于本题临时目录，避免并行操纵同一缓存或发布路径。
- 两组均启用内存 OPcache，固定 `revalidate_freq=0`、`file_update_protection=0`，关闭文件缓存及 JIT。基线 `opcache.validate_timestamps=0`，对照 `opcache.validate_timestamps=1`，这是主对照唯一变化的配置参数。发布脚本内容、路径、v1/v2 版本及请求顺序保持一致。

## 对照和机制观测

1. 两组播种同一绝对路径的目标脚本 v1，至少两次从 FPM 请求执行目标脚本，证实两次返回 v1 且内存缓存已收录该绝对路径，收录后的暖请求产生目标条目命中。记录缓存身份和 FPM 的有效配置。通过 FPM 内的 `opcache_get_status(true)` 采集目标路径条目，记录缓存命中数、时间戳等适用字段；命中须来自目标脚本条目。
2. 对两组以同一方式原子替换目标脚本为 v2。为两个版本指定明确不同的秒级文件修改时间并记录内容摘要。随后在 FPM 内先核对当前磁盘路径、时间戳和内容摘要，再执行目标脚本，保留替换前后及访问前后的条目、返回版本和有效配置。固定发布与请求次序，排除代理响应缓存、路径变化与时间戳重合。
3. 主对照结束后，两组均在各自 FPM 内调用 `opcache_invalidate(绝对路径, true)`，重新访问应执行 v2，并再次出现该脚本缓存条目。此步骤用于验证发布可通过显式失效生效。保留回执和前后读数。

| 分组 | 同路径替换之后、主动失效前 |
| --- | --- |
| `validate_timestamps=0` | 已验证磁盘为 v2，第一次新请求仍执行 v1，目标脚本的缓存命中继续增加。 |
| `validate_timestamps=1` | 已验证磁盘为 v2，第一次新请求执行 v2，缓存中目标条目反映新版本的重新校验和编译。 |

如果已证明 FPM 缓存命中、配置生效、磁盘确已替换且没有重启/主动失效，基线首次请求仍切换 v2，或开启校验组首次请求仍执行 v1，则推翻预期。缓存未命中、两组共用缓存身份、目标路径/时间戳丢失或配置未生效时保留证据并补测。缓存字段受配置影响时保留原始条目，并使用目标命中、版本、可用字段及缓存身份解释。

## 复跑口径

实施者首跑并在同一 FPM 实例 `reset → seed → run`，复位须清空目标脚本的缓存与发布状态，下一轮重新观测到 v1。审核员从新实例复跑主对照一次，校验实施复位实录与代码。三轮须一致复现目标命中和版本序列，记录环境、实例身份和清理证据。验证范围为 FPM 内存 OPcache、单路径原子替换和实测配置。软链接切换、多副本、预加载和吞吐留待后续对照。[OPcache 配置](https://www.php.net/manual/en/opcache.configuration.php#ini.opcache.validate-timestamps) · [缓存状态](https://www.php.net/manual/en/function.opcache-get-status.php) · [显式失效](https://www.php.net/manual/en/function.opcache-invalidate.php)
