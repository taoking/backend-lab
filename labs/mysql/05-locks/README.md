# MySQL 05 · 锁等待与死锁

两个事务更新相同的订单时，按什么顺序会等待，按什么顺序会形成死锁？[运行前设计](design.md)固定两条主键记录、两个更新事务及增量，只改变事务 B 的更新顺序。

## 环境配置

依赖 Docker Compose、Make 和 Python 3.9+，Python 无需第三方依赖。[共享编排](../_env/compose.yaml)锁定 MySQL 8.4.13 镜像摘要，限定 1 CPU、1280 MiB 内存和 640 MiB 数据目录 tmpfs，监听 `127.0.0.1:13306`。[本题覆盖配置](compose.yaml)开启 Performance Schema 与 InnoDB 死锁检测。`make up` 使用实验实际使用的容器内 Unix socket 查询服务端设置，两项都启用才通过。

## 测试代码

[种子 SQL](seed.sql)建立 `lab_mysql_05.orders`，两条记录的 `amount` 初始为零。[编排脚本](lock_lab.py)使用两个持续连接的 `mysql` CLI 会话执行显式事务，再由第三个只读会话核对初始/最终值、等待关系和 InnoDB 死锁诊断。脚本从语句完成回执或真实的锁等待边推进调度。轮询间隔用于限制取样频率，所有客户端等待都有上限。

A 总是按主键 `1 → 2`，各加 1。B 各加 10，并在同序组按 `1 → 2`，在逆序组按 `2 → 1`。每组先恢复种子值，从两个新会话开始显式事务，并记录实际采用的隔离级别和锁等待超时。日志保留发送到服务器的实验 SQL、客户端错误和诊断内容，逐行去除末尾空白并标记来源会话。

## 运行命令

从本目录执行。先确认 `lab-mysql` 和 `13306` 独占。本题与其他 MySQL 实验共用 Compose 项目名。

```sh
docker compose -p lab-mysql -f ../_env/compose.yaml -f compose.yaml ps -a
make up
make seed
make run
make reset
make seed
make run
make down
```

空实例的 `existing_lab_schema` 应为 `0`。`reset` 只删除 `lab_mysql_05`，检查 `remaining_schema` 为 `0` 且实例 UUID 与 `make up` 一致。发生错误时保存当前输出，再执行 `make down` 并核对资源释放。`down` 清理独占的临时项目，销毁其中的临时数据。

## 预期现象

- 同序组中 B 请求主键 1 的锁，被 A 阻塞。A 更新主键 2 并提交后，B 完成更新并提交。最终两行均为 11。
- 逆序组中 A 请求主键 2 的锁，被 B 阻塞。B 随后请求主键 1，形成循环依赖。预期有一个事务收到 `1213 (40001)`，另一个提交。最终两行的值取决于提交者，A 提交时均为 1，B 提交时均为 10。用死锁报告与错误回执确认受害者。
