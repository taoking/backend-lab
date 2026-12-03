# Redis 05 独立审核

审核员 `redis-05-auditor` 于 2026-12-03（Asia/Singapore）审核实施提交 `a58754aeaff6d46609c1c11d1fa4d548b3197383`。以 `executor-01` 与独立 `auditor-02` 的首轮和反序复位轮进行对照。`auditor-01` 保存等待 Docker 独占窗口期间完成的静态审查与作者日志重算。[预注册设计](../design.md) · [作者重算记录](auditor-01/author-recompute.txt)

decision PASS

## 静态审查

- Compose 锁定 Redis 7.4.7、Python 3.12.12 的镜像摘要，Redis 限 2 CPU、768 MiB，客户端限 2 CPU、256 MiB。客户端使用同 UID 和共享 PID namespace 读取 Redis PID 1 的进程与 cgroup 数据。五步入口在每臂重新创建 Redis、清掉前一臂的 RDB 文件，从空库和空目录播种。保留首轮最后一个进程用于复位验证，复位后按阶段内反序重建受测进程。[Compose](../compose.yaml) · [入口](../run.sh)
- 所有臂复用 32,768 个等长键及 128 MiB 逻辑载荷，检查编码、长度、无 TTL、种子和载荷哈希。阶段 A 固定禁用 THP，零写入、集中与分散臂共用采样节奏。两个写入臂保持 `SETRANGE` 偏移、补丁值序列、写量与计划时序一致，仅改变目标键。阶段 B 固定分散轨迹，切换 Redis 启动时的进程级 THP 模式，核对实际大页和成功覆盖。[客户端实现](../cow.py#L151) · [矩阵校验](../cow.py#L314)
- Redis 7.4.7 从子进程的 `Private_Dirty` 取估计值并传给父进程，`rdb_last_cow_size` 保存该任务所报告的峰值。窗末同步核对的 `current_cow_peak` 对应更短的观测范围。cgroup 分开采集 `anon` 和 `file`，进程级 THP 观察 `THP_enabled` 及 `AnonHugePages` 以验证实际 PMD 映射。README 对指标、工程解释和局限的表述与实现一致。[Redis 子进程采样与上报](https://github.com/redis/redis/blob/7.4.7/src/childinfo.c#L43-L102) · [Redis THP 控制](https://github.com/redis/redis/blob/7.4.7/src/server.c#L5746-L5775) · [Linux 大页观测](https://docs.kernel.org/admin-guide/mm/transhuge.html#monitoring-usage)

## 独立复跑

北京时间 20:00:34 至 20:06:59 在 Docker Desktop Linux aarch64 VM 采样。Docker 29.4.2、Compose 5.1.3、Linux 6.12.76-linuxkit、VM 10 CPU 和 8,321,712,128 字节内存。采样前无运行容器、项目容器、网络、卷或专用数据目录，回环 13479 可绑定。74 条实时 Docker 启动和退出事件均属于本实验，59 条可回放事件与实时流尾段一致。367 次宿主快照未见其他运行容器，1 分钟宿主负载为 2.29–4.64。逐臂将 Docker 容器事件按 UTC 对齐，Redis 和发压客户端在每个写窗持续存活。[环境](auditor-02/environment.txt) · [实时事件](auditor-02/docker-events.txt) · [回放](auditor-02/docker-event-replay.txt) · [宿主快照](auditor-02/host-load.txt)

两轮顺序符合设计。两轮 10 个 `run_id`、Redis 容器 ID 和发压客户端 ID 均各自唯一，与作者批次无交集。每臂有一次成功 `BGSAVE`，从触发应答后开始固定 2 秒窗口，41 个探针确认同一个 Redis 父进程和同一个 RDB 子进程，身份按 PID 与启动刻度判断。按单调时钟窗内逐条计数，两个零写臂为零，两个集中臂各完成 4,000 次写入覆盖 32 键，六个分散臂各完成 4,000 次写入覆盖 4,000 键。阶段 B 每轮的两个模式有 200 批逐批一致的成功目标。复位保留首轮最后一臂的 `run_id`，从 32,768 键清为 0，并删除 `dump.rdb`。[独立首轮](auditor-02/fresh.txt) · [独立复位轮](auditor-02/after-reset.txt) · [四轮独立重算](auditor-02/verification.txt)

| 轮次 | A 集中减零写，字节 | A 分散减零写，字节 | A 分散减集中，字节 | B 最终 COW `no − yes`，字节 | B 两秒采样峰值 `no − yes`，字节 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 作者首轮 | 208,896 | 16,412,672 | 16,203,776 | 192,512 | 20,480 |
| 作者复位轮 | 245,760 | 16,400,384 | 16,154,624 | 110,592 | 188,416 |
| 审核首轮 | 221,184 | 16,416,768 | 16,195,584 | 102,400 | −253,952 |
| 审核复位轮 | 241,664 | 16,375,808 | 16,134,144 | 65,536 | −118,784 |

## 教学有效性（L2）

- 阶段 A 的写量控制和覆盖差异在四轮复现。独立两轮零写入的最终 COW 为 1,499,136 和 1,490,944 字节，显示后台保存自身已有约 1.4 MiB 基线。独立首轮分散臂从首探针到末探针，容器总内存增加 20,799,488 字节，其中 `anon` 增加 16,994,304 字节，`file` 增加 3,694,592 字节。用 COW 解释写覆盖效应时，同时观察匿名内存与文件缓存才能对照总内存变化。[逐臂内存重算](auditor-02/verification.txt)
- 阶段 B 的 `THP_enabled` 在 `yes/no` 臂分别为 0/1。四轮保存前，禁用臂与允许臂的父进程 `AnonHugePages` 分别为 4,096 KiB 和 174,080 KiB，相差 166 MiB，相当于 83 个 2 MiB PMD 大页。基本页为 4 KiB，全局策略始终是 `[always] madvise never`。独立两轮允许臂的父进程 `AnonHugePages` 在窗后均为 4,096 KiB，cgroup `anon_thp` 也下降到 4,194,304 字节。干预实际生效，允许臂最终 COW 在这四对中高 64–188 KiB。两秒采样峰值的方向随批次而变，结论范围限本环境和完整保存任务的 Redis 估计峰值。汇总计数无法定位页表操作和单键触发的内核事件。[THP 时间点和配对](auditor-02/verification.txt)

## 检查与清理

`python3 record.py results/auditor-02` 退出 0。独立重算从原始 JSON、Docker 事件和快照读取，使用 Python 标准库，不导入受审实验模块。归档时仅去掉 Compose 进度显示的行尾空格，首轮 74 行、复位轮 66 行、清理 6 行，JSON 采样记录和 Docker 事件保持原样，随后对归档文件再次重算。复跑结束后再次查询 Docker 并绑定回环端口，确认项目容器、网络、卷和专用数据目录已清理，13479 已释放。[重算](auditor-02/verification.txt) · [清理](auditor-02/cleanup.txt)

已执行 `sh -n run.sh`、`docker compose -p lab-redis -f compose.yaml config --quiet`、`python3 -B -m unittest discover -s scripts -p 'test_*.py'`（10 项通过）、`git diff --check`、`git diff --cached --check` 和 `python3 scripts/lab.py --base a58754a`，均退出 0。
