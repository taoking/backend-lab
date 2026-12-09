# 首批中止原因

Darwin 的 `ps -M -o pid= -p PID` 同时输出默认的 PID 列和追加的 PID 列。首批代码按空白分词计数，现场交叉核对得到 2 对 1、42 对 21、108 对 54。首批 OS 线程值及增量不可直接使用。确认缺陷后中止正式批次，保留已产生的输出。新批次从空实例开始，线程和 FD 分别按 Darwin libproc 返回的线程 ID 条目与 FD 条目计数。

[现场交叉核对](sampler-crosscheck.txt) · [首跑现场](fresh.txt) · [清理](cleanup.txt)
