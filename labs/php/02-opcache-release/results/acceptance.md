# PHP 02 · OPcache 发布与显式失效验收书

2026-12-10，统筹者 `php-02-coordinator` 基于预注册设计 `a05b179`、实施 `826bc97` 与独立审核 `f3a508f` 签收。正式证据为两个实施轮次和一个独立复跑轮次。[独立审核](audit-01.md) · [逐组复算](auditor-01/verification.txt)

decision PASS

| 门禁 | 核验结果 |
| --- | --- |
| 1 选题确认与假设 | 用户确认纯 PHP 顺序，设计预注册同路径原子发布与时间戳校验的单变量对照。[设计](../design.md) |
| 2 环境与版本 | PHP-FPM 和 OPcache 8.4.28、Nginx 1.30.8、Linux arm64，镜像摘要、资源和两个缓存身份均已核对。[独立环境](auditor-01/environment.txt) |
| 3 清晰实现与命令 | 五步入口经 HTTP 验证实际 FPM，复位清除旧条目的可用态和发布文件，保留 FPM 实例。[运行命令](../README.md#运行命令) · [复位实录](executor-03/after-reset.txt) |
| 4 事前预期 | 已登记暖缓存命中、配置生效、mtime 改变、首次执行版本、显式失效及反例。[预注册设计](../design.md#对照和机制观测) |
| 5 真实原始证据 | 三轮共复算 48 个 HTTP 200 样本，包含磁盘摘要、缓存状态、执行版本和失效回执。[首跑](executor-03/fresh.txt) · [复位](executor-03/after-reset.txt) · [复算](auditor-01/verification.txt) |
| 6 机制证据与教学有效性 | 同一次 v2 文件替换后，关闭校验组旧条目命中 1 → 2 并执行 v1，开启组按新 mtime 重编译并执行 v2。显式失效后可用性为 `false`，两组下一次均重建 v2。[独立复跑](auditor-01/replay.txt) |
| 7 变量控制 | 两个独立 FPM master 使用相同绝对路径、脚本与发布轨迹。只切换 `validate_timestamps`，校验频率均为 0。[审核](audit-01.md#静态审查) |
| 8 局限与版本边界 | 结论限于锁定版本、内存 OPcache 和 mtime 确实改变的同路径发布。状态列表可能保留不可用的条目统计。[局限](../README.md#局限) · [独立审核](audit-01.md#干净环境与独立实测) |
| 9 静态代码与原理审查 | 独立审核核对时间戳触发点、有效配置、逻辑失效及历史失败批次的判据修正。[审核报告](audit-01.md) |
| 10 干净环境独立复跑 | 审核缓存身份与实施轮次互异，统筹复核项目容器、网络、卷及 `13701` 无残留。[独立环境](auditor-01/environment.txt) · [清理](auditor-01/cleanup.txt) |
| 11 工程迁移与面试 | 发布核验应在实际服务请求的 FPM 实例内对齐文件、条目可用性和执行版本。[面试要点](../README.md#面试要点) |

sha256 69d3b6f8747e499c26065b3f759d7ad16bf1e6d102a8ec0f89c845d6e201c800
