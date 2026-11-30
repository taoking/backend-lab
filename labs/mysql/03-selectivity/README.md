# MySQL 03 · 选择性与索引选择

固定订单查询、投影和索引，只改变 100,000 行订单中的待处理比例，观察二级索引查找何时变为全表扫描。[预注册设计](design.md)

## 环境和输入

需要 Docker Compose v2 或更新版本、Make、Python 3.9+。[共享编排](../_env/compose.yaml)沿用 MySQL 8.4.13 固定镜像、1 CPU、1280 MiB 内存、640 MiB 数据目录 tmpfs、64 MiB InnoDB 缓冲池和 `127.0.0.1:13306`。实验通过容器内 root socket 运行，仅在获得 `lab-mysql` 的独占窗口后启动。启动前检查宿主机可用内存、端口监听和项目容器、网络及卷。

`seed` 在 `lab_mysql_03` 生成主键 1 至 100,000。`run` 逐档重建相同的 InnoDB 表，按主键顺序写入相同的主键和 256 字节 payload。命中行由预注册的取模式决定，只改变状态列分布。每档执行一次 `ANALYZE TABLE` 后核对输入，保留原 SQL、统计、传统计划和完整执行树。同档通过一次客户端连接执行，原 SQL 输出在客户端按数值主键排序，并与独立生成的预期字节流比较 SHA-256。[主键生成](seed.sql) · [采样与投影核对](sample.py)

## 预期与命令

0.1% 档预期走非覆盖二级索引，99.9% 档预期扫描整表后过滤。中间六档待实测。只有相邻采样档出现不同访问路径时才报告对应区间。输入、投影返回值及执行树根节点行数都要与每档的设计值一致。

在本目录依次执行，并将首轮和复位轮输出存入不同文件。若中间任一命令失败，保留日志，运行 `make down` 并核对资源释放。

```sh
make up
make seed
make run
make reset
make seed
make run
make down
docker ps -aq --filter label=com.docker.compose.project=lab-mysql
docker network ls -q --filter label=com.docker.compose.project=lab-mysql
docker volume ls -q --filter label=com.docker.compose.project=lab-mysql
lsof -nP -iTCP:13306 -sTCP:LISTEN
```

`reset` 只移除 `lab_mysql_03`，并输出剩余库计数和实例 UUID。确认计数为零，再核对两次 `seed`、`reset` 及两轮采样中的 UUID 相同。`down` 结束本方向临时实例并清理其容器、网络和卷。释放后项目查询应无结果，端口应无监听。

## 实测记录

2026-12-01（新加坡时间）在实现提交 `56b692d` 上完成空实例首轮和同实例复位轮。实际环境为 MySQL 8.4.13 / aarch64、Docker 29.4.2、Compose 5.1.3。启动和复位探针分别返回实验库数量为 0，两轮及复位前后 UUID 均为 `f6b85f97-ecdd-11f1-94c5-b64d86ca274a`。全部 16 档次的输入行数、两种状态的行数、全表 payload 长度、执行树输出及投影 SHA-256 均核对通过。五个 Make 入口在两轮合计七次调用均退出 0。清理后容器、网络、卷查询均为空，13306 已无监听。[启动与环境](results/executor-01/environment.txt) · [首轮](results/executor-01/fresh.txt) · [复位重跑](results/executor-01/after-reset.txt) · [清理](results/executor-01/cleanup.txt)

两轮八档均选择 `idx_order_state` 的非覆盖索引查找。传统计划为 `ref`，执行树仅有索引查找节点且 `loops=1`。0.1% 档符合预期。99.9% 档预期全表扫描，但实际路径仍为索引查找。这八个采样点均无路径切换。下列估算和实际行数在两轮中相同。[首轮执行树](results/executor-01/fresh.txt) · [复位执行树](results/executor-01/after-reset.txt)

| 实际命中比例 | 估算行数 | 实际输出行数 |
| ---: | ---: | ---: |
| 0.1% | 100 | 100 |
| 1% | 1,000 | 1,000 |
| 5% | 5,000 | 5,000 |
| 10% | 10,000 | 10,000 |
| 20% | 36,858 | 20,000 |
| 40% | 49,104 | 40,000 |
| 80% | 49,104 | 80,000 |
| 99.9% | 49,104 | 99,900 |

## 99.9% 档的成本诊断

另启空实例，用相同建表、装载和统计步骤重建 99.9% 档。诊断再次得到 `ref`、估算 49,104 行、实际 99,900 行。优化器跟踪的最终访问路径比较中，`idx_order_state` 的 `ref` 估算成本为 6,329.4，并被选中。表扫描候选估算读取 98,209 行，成本为 10,293.9。同一份跟踪此前的范围分析还列出一个成本为 17,186.7 的 `range` 候选，因成本被淘汰。这是另一种访问方式的估价。跟踪无截断或权限缺失，诊断实例已释放。[诊断命令和完整跟踪](results/executor-01/diagnostic-99900.txt) · [MySQL 8.4 优化器跟踪](https://dev.mysql.com/doc/refman/8.4/en/optimizer-tracing-typical-usage.html)

在这个分布下，最高三档的估算都停留在 49,104，实际命中继续从 40,000 增至 99,900。排查同类慢查时，可对照 `EXPLAIN ANALYZE` 的估算和实际输出，再用优化器跟踪确认当时比较了哪些候选。这里的成本是优化器内部估算，表扫描候选未实跑。实际线上延迟、冷热缓存及其他数据分布仍需另测。
