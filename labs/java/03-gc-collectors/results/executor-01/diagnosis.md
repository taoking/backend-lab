# Java 03 首轮失败诊断

操作者 `java-03-executor`，2026-12-02。本轮九个负载 JVM 都正常结束，归档和统计检查发现分代 ZGC 的全局停顿漏计。本轮数字只用于排查，正式比较使用修正后新编号的首跑及复位数据。

早期解析规则识别 `[gc,phases]` 下的 `[YO]: Pause`。同一版程序的另一次诊断启动保留了分代 ZGC 的完整窗口内 Pause 行。合计 260 条，旧规则命中 25 条，其中小写 `y:` 的 235 条全部漏计。两种大小写来自同一版本 JVM 和同一标签。

```text
[0.269s][info][gc,phases] GC(43) Y: Pause Mark Start (Major) 0.002ms
[0.272s][info][gc,phases] GC(44) y: Pause Mark Start 0.001ms
[0.279s][info][gc,phases] GC(43) O: Pause Mark End 0.002ms
```

原先的复算以初次归档的数据为输入，因此可以核对已收录行的聚合，却无法发现原始 stdout 中有行未归档。修复时同时匹配 Minor 的 `y:`、Major 年轻代的 `Y:` 和 Major 老年代的 `O:`。再用与实验汇总代码无关的规则，对照正式数据每个 JVM 的完整 stdout 和归档，逐行核对数量、顺序和内容。 [诊断采样](diagnostic-zgc-pause.txt) · [首跑归档](fresh.txt) · [复位归档](after-reset.txt) · [清理](cleanup.txt)
