# MySQL 05 · 首次取证中断

`mysql-05-executor` 在实施提交 `a2b30f4` 上发起空实例验证。`make up` 返回 0，Performance Schema 和死锁检测均为 1，实例上的实验库数量为 0。外层取证脚本随后直接进入退出清理。启动后的环境采集、`seed`、`run` 和 `reset` 均未执行。[启动记录](fresh.txt) · [启动前环境](environment.txt)

取证脚本通过 here-document 交给 Bash，调用 `make up` 时没有隔离子命令的标准输入。中断与子进程读走后续批处理输入的情形一致。下一批将脚本作为 `bash -c` 参数传入，并将各记录命令的标准输入显式设为 `/dev/null`。实验入口及 SQL 对照继续使用实施提交原样执行。

`make down` 返回 0，项目容器、网络和卷均无残留，`127.0.0.1:13306` 已可绑定。[清理记录](cleanup.txt)
