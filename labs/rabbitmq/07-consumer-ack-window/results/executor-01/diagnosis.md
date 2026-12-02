# 实施第 1 批归档诊断

首跑实际启动了 RabbitMQ，A 组的运行摘要记录替代交付 1 条及最终业务计数 2，B 组记录替代交付 0 条及最终业务计数 1。[首跑日志](fresh.txt)

日志中原始事件有缺行和 JSON 片段。本机 PHP 8.4.26 下，stdout 和 stderr 共同重定向到普通文件时，向 proc_open 显式传递 PHP 的 STDERR stream 可使文件写入位置回退。同命令改用默认继承文件描述符后，父进程的前后两条输出均完整保留。[最小对照输出](stdio-diagnostic.txt)

本批因观测证据不完整留作失败批次。下一批保留子进程标准错误的默认继承，另外对实际 PID、SIGKILL、两组队列状态、原 ID 和计数的 JSON 事件逐项核验。[清理](cleanup.txt)
