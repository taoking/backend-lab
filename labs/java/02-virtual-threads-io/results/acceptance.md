# Java 02 统筹验收

统筹者 `java-02-coordinator`，日期 `2026-12-02`。立项 `ceecb3a`，实施 `02c3853`，独立审核 `18a94d4`。

decision PASS

sha256 339b0f4d1ef671e05cc8f1a7c02fe1ad3f89d72d8bb0e7e63244eb3dd8f01811

| 质量门禁 | 核对结果 |
| --- | --- |
| 1 选题确认与假设 | 用户指定 02，预注册平台线程与虚拟线程对照、JDK 21 pinning 子实验。[设计](../design.md) |
| 2 环境与版本 | 同一 Darwin arm64、Temurin `21.0.10+7-LTS`，客户端与下游固定 JVM 参数及回环地址。[实施环境](executor-01/environment.txt) · [审核环境](auditor-01/environment.txt) |
| 3 清晰实现与命令 | 五步入口预热、编译、协议探测、清零、复跑和停止均通过。[运行命令](../README.md#运行命令) |
| 4 事前预期 | 线程占用、请求成功和 pinning 均在跑前给出验证口径。吞吐和 P99 未设置优胜倍率。[设计](../design.md) |
| 5 真实原始证据 | 四轮共 16 个正式臂、64 波和 4,608 个成功请求。各 JVM 的时延、波次时间、OS 采样和 JFR 事件可复核。[实施首跑](executor-01/fresh.txt) · [独立首跑](auditor-01/fresh.txt) · [独立复位](auditor-01/after-reset.txt) |
| 6 原理分析 | 128 档平台和虚拟线程组的 OS 线程峰值样本为 154 和 33。下游峰值均为 32，吞吐与 P99 区间重叠。JDK 21 私有 monitor 内睡眠有 8 个可定位事件，基线为 0。[四轮复算](auditor-01/verification.txt) · [独立 JFR 文本](auditor-01/fresh-jfr-monitor.txt) |
| 7 变量控制 | 同档只替换线程工厂，负载、下游、时钟口径、超时和采样共用。Pinning 两组仅改变睡眠期间是否持有私有 monitor。[静态审查](audit-01.md#静态审查) |
| 8 局限与版本边界 | OS 线程峰值为离散采样。结果覆盖指定 JDK、本机合成回环负载与固定下游容量。性能差异按实测范围报告。[实验说明](../README.md#原理分析) |
| 9 静态代码与原理审查 | 独立审核核验提交、控制变量、JFR 堆栈和采样实现，使用 `top` 对照检查 `ps` 的 PID 数据行数。[独立审核](audit-01.md) · [采样交叉检查](auditor-01/darwin-ps-crosscheck.txt) |
| 10 干净环境独立复跑 | 独立环境首跑与复位均通过，复算各臂及 JVM 标识。实施与审核的资源均已释放。[复跑核对](auditor-01/verification.txt) · [独立清理](auditor-01/cleanup.txt) |
| 11 工程迁移与面试要点 | 分别看客户端线程、下游容量、吞吐和尾延迟，并用 JFR 堆栈定位 JDK 21 的 pinning。[面试要点](../README.md#面试要点) |

统筹者按原始输出复算 16 个独立客户端 JVM 的计数、P99、吞吐、采样边界及四组 JFR 对照。已核对 `13520`、实验 JVM、`.lab-data/`、`lab-java` 容器、网络和卷均无残留。
