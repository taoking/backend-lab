# 独立审核首批的同机重叠

本批于 2026-12-01 11:06:29 UTC 从空 Docker 与空数据目录启动。独立首轮和复位轮的命令返回 0，技术断言通过，资源已清理。[环境](environment.txt) · [首轮](fresh.txt) · [复位轮](after-reset.txt) · [清理](cleanup.txt)

复位轮 AOF 分散写 COW 的 Redis 子进程从 11:11:55.534 运行至 11:12:29.240 UTC。Docker 实时事件和镜像回查显示两个外部 PostgreSQL 18.7 容器在上述窗口运行，分别为 11:11:58.042–11:12:02.940 与 11:12:20.617–11:12:24.989。COW 与 cgroup 峰值覆盖了整个子进程生命周期，因此本批仅作为同机负载重叠的历史证据，另取空窗完整复跑。[Redis 服务日志](redis-server.txt) · [Docker 实时事件](docker-events.txt) · [外部镜像回查](foreign-images.txt)
