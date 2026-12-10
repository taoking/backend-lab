# PHP 04 · Laravel Octane 请求对象生命周期验收书

2026-12-10，统筹者 `php-04-coordinator` 根据设计 `0ee163b`、实施 `09c7e78` 和独立审核 `6b08247` 签收。实施首跑、同容器内 worker 复位重跑与独立新容器复跑共完成 9 笔 HTTP 200 样本。三轮均得到持有首次请求组旧读 `2/3`、逐次传入当前请求组 `0/3`。[独立审核](audit-01.md) · [三轮复算](auditor-01/recompute.txt)

decision PASS

| 门禁 | 核验结果 |
| --- | --- |
| 1 选题确认与假设 | 用户指定同 worker 连续请求与单例保存 `Request`。设计事先固定比较实际读取对象和标记。[设计](../design.md) |
| 2 环境与版本 | Linux arm64、PHP 8.4.28 CLI、Laravel 13.46.0、Octane 2.27.0、RoadRunner 3.3.2。固定镜像摘要和 Composer lock，实测 1 CPU、512 MiB、单 HTTP worker。[审核环境](auditor-01/environment.txt) |
| 3 清晰实现与命令 | 五步入口从真实 HTTP 协议执行。复位通过 RoadRunner RPC 换 worker，保留容器。[运行命令](../README.md#运行命令) · [复位原始输出](executor-02/after-reset.txt) |
| 4 事前预期 | 冻结设计预先定义预期读取矩阵、证伪和采样无效条件。[机制观测和判据](../design.md#机制观测和判据) |
| 5 真实原始证据 | 三批 HTTP 状态和原始 JSON 可逐条核对。持有组为 `AAA`、`DDD`、`AAA`，逐次传入组为 `ABC`、`DEF`、`ABC`。[首跑](executor-02/fresh.txt) · [复位](executor-02/after-reset.txt) · [独立复跑](auditor-01/replay.txt) |
| 6 机制证据与教学有效性 | 根容器和沙箱的 `request` 都严格等于当次对象，已预解析的服务在两容器中共享。实际读对象和当次、首次对象的严格引用比较解释两组差异。[教学有效性核对](audit-01.md#教学有效性) · [三轮复算](auditor-01/recompute.txt) |
| 7 变量控制 | 同一次请求调用两个同类单例，服务的唯一区别是是否把首次 `Request` 保存在属性中。[静态审查](audit-01.md#静态审查与变量控制) |
| 8 局限与版本边界 | 结论覆盖固定版本、单 RoadRunner HTTP worker、在根容器预解析的单例和首次业务调用保留请求对象。[局限](../README.md#局限) |
| 9 静态代码与原理审查 | 独立审核核对默认监听、容器浅克隆、请求重绑定、同类服务的单一干预及弱引用观测。[审核报告](audit-01.md) |
| 10 干净环境独立复跑 | 独立容器 ID `08b6467b…`，实施容器为 `209d7918…`。统筹者复核项目容器、网络、卷清单为空，`127.0.0.1:13702` 返回 `ECONNREFUSED`。[审核环境](auditor-01/environment.txt) · [清理](auditor-01/cleanup.txt) |
| 11 工程迁移与面试要点 | 排查旧值时同时核对容器当前绑定和服务的读取对象。调用常驻服务时可传入当次所需字段。[原理分析](../README.md#原理分析) · [面试要点](../README.md#面试要点) |

sha256 7e49334f60ccfd569e1ad5cfb8ac728eda7c6f5f6798e16bf34a7340408b0a60
