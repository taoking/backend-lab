# Redis 02 · 作者复位轮环境交叉核对

统筹者 `redis-02-coordinator` 于 2026-12-01（新加坡时间）检查 Docker 守护进程的容器事件。下表保留当时查询中的相关启动与退出记录，时间为 UTC+08:00。查询用 `docker events --since 30m --until <结束时刻> --filter type=container --filter event=start --filter event=die`，再按 Compose 项目名筛选。

| 时间 | 事件 | Compose 容器 |
| --- | --- | --- |
| 16:06:04 | start | `lab-redis-client-run-66a0961f6c6e` |
| 16:06:53 | start | `lab-mysql-mysql-1` |
| 16:07:01 | die | `lab-mysql-mysql-1` |
| 16:08:11 | start | `lab-mysql-mysql-1` |
| 16:08:20 | die | `lab-mysql-mysql-1` |
| 16:08:45 | die | `lab-redis-client-run-66a0961f6c6e` |

Redis 客户端对应[作者复位轮](executor-01/after-reset.txt)。事件证明两个 Compose 项目曾同时运行。MySQL 容器活动对尾延迟差异的具体贡献无法从事件推定。保留作者原始证据与此前 `EXECUTED` 事件，另建批次完成无其他实验容器重叠的空实例首跑和复位重跑，再收集独立审核签署。受测代码与预注册设计沿用原提交。
