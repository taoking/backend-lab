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

首轮与同实例复位重跑待采样。
