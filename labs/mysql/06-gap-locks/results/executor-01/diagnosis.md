# MySQL 06 · 首次取证中断

2026-12-02，实施者 `mysql-06-executor` 使用提交 `70a4107` 启动空实例。容器启动成功，Unix socket 查询返回 `performance_schema=1`，实验库数量为 0。取证脚本随后进入退出钩子，未采集启动后环境和实验事务。[启动及空库](fresh.txt) · [启动前环境](environment.txt)

外层 Bash 从 here-document 读取命令，`make up` 内的 Compose exec 继承同一标准输入。日志显示 Bash 在 `make up` 返回后直接清理，且退出钩子中的状态为 0，符合子进程读完剩余命令输入的情形。下一批将 Bash 文件与命令标准输入分开，重跑同一实验实现。

`make down` 返回 0，项目容器、网络和卷均为空，`127.0.0.1:13306` 可绑定。[清理记录](cleanup.txt)
