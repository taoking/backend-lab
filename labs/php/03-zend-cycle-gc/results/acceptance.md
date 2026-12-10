# PHP 03 · Zend 引用计数与循环回收验收书

2026-12-10，统筹者 `php-03-coordinator` 基于预注册设计 `76b6b68`、实施 `8b7e07d` 和独立审核 `86e90b1` 签收。实施首跑、同容器复位重跑与独立新容器复跑均完成两组。[独立审核](audit-01.md) · [逐组复算](auditor-01/verification.txt)

decision PASS

| 门禁 | 核验结果 |
| --- | --- |
| 1 选题确认与假设 | 用户确认纯 PHP 顺序。设计以撤销外部强引用后的对象生命周期区分两种拓扑。[设计](../design.md) |
| 2 环境与版本 | PHP 8.4.28 CLI、Linux arm64、固定镜像摘要与资源。运行时验证 GC 开启、默认 Zend 分配器与 CLI OPcache 关闭。[独立环境](auditor-01/environment.txt) |
| 3 清晰实现与命令 | 五步入口以独立 CLI 进程比较拓扑，`reset` 清除输入并保留容器。[运行命令](../README.md#运行命令) · [复位](executor-01/after-reset.txt) |
| 4 事前预期 | 预先定义两组弱引用存活、循环候选、显式 GC 以及采样无效的条件。[机制与判据](../design.md#机制观测和预期) |
| 5 真实原始证据 | 实施和审核的 6 个 CLI 对照样本及 32 条原始 RSS 行均可逐条复算。[首跑](executor-01/fresh.txt) · [复位](executor-01/after-reset.txt) · [独立复跑](auditor-01/replay.txt) |
| 6 机制证据与教学有效性 | 无环组存活 256 → 0 → 0，成环组 256 → 256 → 0，`runs` 在显式收集前后从 0 变 1。独立补充探针仅遍历弱引用包装器即可产生 256 个候选根，探针的目标存活数为 0。[逐组复算](auditor-01/verification.txt) · [补充探针](auditor-01/roots-probe.txt) |
| 7 变量控制 | 每组独立进程、128 对节点、4 MiB 名义载荷及相同强引用移除操作，成环组仅增加一条反向引用。[静态审查](audit-01.md#静态审查) |
| 8 局限与版本边界 | 结论限固定版本和双节点合成对象图。三轮成环组显式收集时 PHP 已用减少 5,263,200 B，Zend 保留与 RSS 各减少 2 MiB。绝对 RSS 有小幅漂移。[内存复算](auditor-01/verification.txt) · [局限](../README.md#局限) |
| 9 静态代码与原理审查 | 独立审核核实外部引用释放、采样对象在表达式后的生命周期、回收计数口径和三类内存读数。[审核报告](audit-01.md) |
| 10 干净环境独立复跑 | 审核容器与作者容器身份不同，统筹者核实项目容器、网络、卷为空，运行无宿主端口。[环境](auditor-01/environment.txt) · [清理](auditor-01/cleanup.txt) |
| 11 工程迁移与面试 | 排查常驻进程时，把对象存活、Zend 已用和保留、进程 RSS 按同一进程和阶段对齐。[面试要点](../README.md#面试要点) |

sha256 5dcf2cd41d7c7925e1924c37b25de7ce2b33e1c93bf65078449744a4e6f3aed3
