# MySQL 01 验收书

2026-12-01，Lab Director `coordinator`。作者 `executor-session`、审查人 `review-session` 和验证人 `verify-session` 分别交回独立工作树。本轮签收范围为 MySQL 8.4.13、arm64、单实例、等频合成订单的逻辑访问路径。执行者首次启动失败的记录与修复均保留。

decision PASS

| 门禁 | 验收判断及定位依据 |
| --- | --- |
| 1 问题与假设 | 设计提交 7800b20 区分谓词与投影两类变化，列明可推翻预期的其他访问路径。[设计](../design.md) |
| 2 环境与版本 | 作者与验证者独立记录相同镜像摘要、实际版本，运行在不同 UUID 的实例。[作者环境](executor-02/environment.txt) · [复跑日志](verifier-01/replay.txt) |
| 3 实现与命令 | Makefile、种子、查询脚本、共享编排在受测实现 70531ce 和验收基线之间零差异。[运行入口](../Makefile) |
| 4 事前预期 | 实现提交 1eb6ffc 在首轮运行前记录四组预期、数据公式和允许波动的指标。[实验说明](../README.md) |
| 5 原始证据 | 作者首次 TCP 探针 1130 异常可定位，改用 socket 后的 SQL、输出、复位和退出码均归档。[失败诊断](executor-01/diagnosis.txt) · [成功首轮](executor-02/fresh.txt) · [复位重跑](executor-02/after-reset.txt) |
| 6 原理与结果 | 次列谓词扫描 10,000 条索引记录再过滤至 2,000；两列谓词等值查找 2 条。投影增加 payload 后需要取聚簇记录。首轮各节点估算与实际在实验说明中逐项对应。[分析](../README.md) |
| 7 对照与控制 | A/B/C 固定投影和输入，对比谓词；C/D 保持两条命中记录，只改变投影。审查人独立重算各组行数、主键和与 CRC。[审查记录](review-01.md) |
| 8 局限与版本 | 单次耗时与实际磁盘 I/O 没有因果依据，谓词变化伴随选择性变化；该组结果只适用于已测版本、数据和会话条件。[技术边界](review-01.md) |
| 9 独立技术审查 | 1c3f76a 由 review-session 检查设计、实现与作者证据，给出复跑判据，无阻断项。[签署原文](review-01.md) |
| 10 独立验证 | 18188b9 由 verify-session 从空项目新建实例，复跑与复位后结果一致。项目资源清理后三类查询均无 ID。[验证记录](verifier-01/verification.md) |
| 11 工程价值 | 可用于定位订单列表慢查的扫描和过滤节点，以及改变返回字段后失去覆盖的原因。迁移到生产前须用实际分布、写入负载重新衡量索引成本。[排查与面试要点](../README.md#面试要点与工程迁移) |

验收前运行 `git diff --exit-code 70531ce HEAD -- labs/mysql/01-composite-index/{Makefile,seed.sql,queries.sh} labs/mysql/_env` 退出 0，`python3 scripts/lab.py --base f97393b` 显示 VERIFIED=1。Director 再次按项目标签检查容器、网络、卷，均为空。以下指纹绑定本批材料。

sha256 fd246366da4f296d511516784b10a565c817569620b139153358c4570ed3f5d0
