# MySQL 01 独立技术审查

2026-12-01，Technical Reviewer `review-session`。审查基线为 `7b883dc`，作者交付为 `be2c767`，实际运行的实现为 `70531ce`。按下列材料核对后，允许交给独立验证者复跑。

decision PASS

| 核对项 | 证据与技术判断 |
| --- | --- |
| 假设与对照 | `7800b20` 的[设计](../design.md)先于实现和采样。A/B/C 固定投影、统计信息和会话，改变等值谓词。命中率也随谓词变化，因此这组实验支持解释各自的访问节点，单独估计列次序对时延的因果效应需要另设对照。C/D 固定谓词与记录，只增加 payload。[查询代码](../queries.sh) |
| 环境和异常 | 编排固定镜像摘要、资源上限和表引擎。首轮 TCP 探针连续 1130，同容器 socket 查询得到 8.4.13；中止等待并执行 down 后 make up 退出 2。后一批采用最终 mysqld 的 socket 探针，显示 Healthy，随后采样成功。失败原因、修正和正常入口均能从两批记录追溯。[故障诊断](executor-01/diagnosis.txt) · [启动记录](executor-02/environment.txt) |
| 输入和结果 | 审查时用 Python 按种子公式独立生成 10,000 行并重算四个投影的行数、主键和及 CRC 异或值。首轮和复位两份原文均与重算一致。C/D 的主键由公式得 3043、8043，和为 11086。CRC 可检出一部分变化，其相等不构成行集等同性证明。[种子](../seed.sql) · [首轮](executor-02/fresh.txt) · [复位](executor-02/after-reset.txt) |
| 执行计划 | A 的 ref 使用 4 字节，输出 10 行。B 的全覆盖索引扫描估算 10,043、实际 10,000；父节点过滤后估算 1,004、实际 2,000。各节点 loops=1。C 和 D 均用两个常量定位 2 条，只有 C 的执行树带覆盖标记。D 需要通过聚簇记录取得 payload，这一解释来自投影、DDL、访问计划和 InnoDB 存储结构；磁盘读次数尚无观测。[首轮原文](executor-02/fresh.txt) · [MySQL 二级索引说明](https://dev.mysql.com/doc/refman/8.4/en/innodb-index-types.html) · [迭代器指标](https://dev.mysql.com/doc/refman/8.4/en/explain.html#explain-analyze) |
| 工程边界及清理 | 排查订单列表可先分清取行与过滤节点，再检查投影是否覆盖。单实例 MySQL 8.4.13、等频分布、单会话和 tmpfs 只支持本组访问计划判断。reset 后实验库残留计数为 0，重建时 UUID 相同。作者的 down 后记录按项目标签查询容器、网络和卷，结果为空。[复位记录](executor-02/after-reset.txt) · [释放记录](executor-02/cleanup.txt) |

**审查发现与交接。** 本轮无阻断项。生产中若要据此改索引，另需在目标版本、真实数据分布和负载下测写入成本及尾延迟。验证者应从全新数据实例运行，核对 UUID、行数/主键和、各查询实际节点与覆盖标记，保留正常退出和资源释放证据。估算与时间允许波动。

## 审查命令

- `git diff --exit-code 70531ce..HEAD -- labs/mysql/01-composite-index/{seed.sql,queries.sh,Makefile} labs/mysql/_env/` 退出 0，受测实现和编排一致。
- `bash -n labs/mysql/01-composite-index/queries.sh` 退出 0。用 `python3` 标准库中的 zlib.crc32 逐行计算以 0x1F 分隔的 ASCII 投影，两批日志均匹配四个预期三元组。各组 CRC 依次为 3353496636、220098631、2186649309、689514551。
- `diff -u labs/mysql/01-composite-index/results/executor-02/{fresh,after-reset}.txt` 退出 1。逐段检查差异仅为 reset 的操作输出及执行树的耗时。
