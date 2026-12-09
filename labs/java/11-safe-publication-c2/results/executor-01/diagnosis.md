# 首次实施取证失败

jcstress 完成四个 fork。证据采集器将 HotSpot 的 `actor-pidNNN.xml` 误映射为 `deopt-pidNNN.txt`，统一日志实际生成 `deopt-NNN.txt`。独立诊断自旋首例又发现 Xcode 默认省略连续零字，导致主代码区间的字节校验失败。修复 PID 映射，用 `--disassemble-zeroes` 保留完整区间，新建批次从空目录开始。该批未进入复位轮。
