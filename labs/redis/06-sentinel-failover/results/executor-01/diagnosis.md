# 实施首批无效：Docker DNS 撤下旧主名称后进入 Sentinel TILT

首个通畅 `SET` 臂完成共同基线及三 Sentinel quorum 检查。目标写入返回 `OK`，故障前副本读到 `written`。Docker 记录旧主收到 SIGKILL、退出 137，距目标写入锚约 2054 ms。客户端在 30 秒内未发现新主，矩阵中止。[现场输出](fresh.txt) · [Docker 事件](docker-events.txt)

镜像、版本和实验容器仍符合设计。首版编排让 Sentinel 使用 Docker 服务名 `primary`。旧主退出后 Docker 撤下该 DNS 记录，三个 Sentinel 陆续报告 `Failed to resolve hostname 'primary'`，随后报告 `+tilt`，期间客户端还遇到 Sentinel 命令响应超时。副本使用的转发服务也持续遇到旧主名称解析失败。这组采样缺少有效晋升和最终逐键读值，无法检验该臂的故障恢复结果。

下一批让 Sentinel、转发服务、复制连接和副本通告使用项目内部的数字地址，避免故障后服务名失效引入同步解析等待。拓扑、应用协议、时序和判据沿用预注册设计。已清理本项目容器、网络、卷与临时数据。[清理实录](cleanup.txt)
