# Java 11 · 安全发布与 C2 自旋 · 统筹验收

统筹者 java-11-coordinator。设计 fa55272，实施 c7da088，独立审核 384fd84。

decision PASS

sha256 14abcae97d84034c855866bbff48603a2cbdb495916429bfe456770c2e719c83

| 质量门禁 | 依据 |
| --- | --- |
| 1 选题与假设、2 版本环境 | 用户确认 L3 消息传递和 C2 自旋，锁定 Temurin 21.0.10+7、Darwin arm64 和 jcstress 0.16。[设计](../design.md) · [独立环境](auditor-01/environment.txt) |
| 3 入口、4 预期、5 原始证据 | 五步入口可执行。实施者空环境首跑、复位重跑，审核员从受审提交独立构建与复跑。首批取证脚本缺陷单独归档。[运行说明](../README.md) · [首批诊断](executor-01/diagnosis.md) · [独立运行](auditor-01/jcstress.txt) |
| 6 机制、7 变量控制、8 版本边界 | 同组内唯一自变量为 ready 是否 volatile。按 PID、编译 ID、调用点、字段偏移和机器字匹配到实际 fork 及自旋 JVM。证据覆盖受控普通入口 C2，未覆盖默认分层编译或 OSR。[证据及局限](audit-01.md) |
| 9 独立静态审查、10 干净复跑与清理 | 审核员独立核对状态初始化、Actor 调用与循环回边，从干净目录完成四个实际统计 fork 和六个自旋 JVM。jcstress 内部动态回环端口在运行后释放。本题无需预分配服务端口。[独立审核](audit-01.md) · [清理核验](auditor-01/cleanup.txt) |
| 11 工程与面试 | 从发布标记追到 acquire/release 及其保护的普通字段，结合写者完成证据和回边指令分析自旋超时。[面试要点](../README.md#面试要点) |

三轮累计普通组 423 / 32,161,906 条出现旧载荷，volatile 组 0 / 31,035,506。普通自旋 9 / 9 在写者完成后仍超时，volatile 自旋 9 / 9 正常退出。普通 writer 的受测 C2 版本先写标记再写载荷，volatile 组的标记写读分别使用 stlrb / ldarb。普通自旋回边不再读取字段，volatile 自旋回边仍重读。[实施复算](executor-02/verification.txt) · [审核复算](audit-01.md)
