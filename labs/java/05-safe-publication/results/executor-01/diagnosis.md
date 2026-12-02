# 实施批次 01 取证中断

2026-12-02，实施者 `java-05-executor`，Temurin 21.0.10+7-LTS，Darwin arm64。

首跑和复位重跑均以 0 退出，四个分组均统计到 1,048,576 次观察，两个组两轮都读到 `ready=true`，旧载荷和其他值均为 0。日志保留在 [首跑](fresh.txt) 与 [复位重跑](after-reset.txt)。

外层取证命令使用 `sh -ex "$batch"`，把归档目录当成了要执行的脚本，清理阶段以 126 退出，`down` 当时尚未运行。[原始退出输出](cleanup.txt)

随后以 `sh -ex -s "$batch"` 从标准输入执行清理命令并在命令中读取 `$1`。补跑的 `down` 成功，确认临时目录移除、归档仍在，现场无本实验 JVM。[补做清理](cleanup-recovery.txt)

修复外层取证调用后重新从空环境执行完整流程，结果另存 [批次 02](../executor-02/environment.txt)。
