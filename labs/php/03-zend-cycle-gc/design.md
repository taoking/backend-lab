# 03 Zend 引用计数与循环回收 · 运行前设计

按用户确认的纯 PHP 路线，在 02 签收后验证移除最后一条外部强引用时，对象拓扑如何影响释放时点。深度 L2，通过 `WeakReference` 观察对象存活，通过 `gc_status()` 核对循环候选与回收事件。Zend 内存统计和 Linux RSS 用于区分对象释放、分配器保留与进程驻留页。

## 固定环境和输入

- 在 `php:8.4.28-fpm-bookworm@sha256:e4b1eec29a5be22428aa93fb43da75a0e39006e403da0c3e93631dde92f067df` 使用 PHP CLI `8.4.28`，Linux arm64，1 CPU、256 MiB。固定 `memory_limit=128M`、`zend.enable_gc=1`、`opcache.enable_cli=0` 和默认 Zend 内存分配器。Compose `lab-php`，无宿主端口，无外部依赖。
- 每组在独立的新 CLI 进程内分配 128 对对象，一个对象持有另一个。每个对象携带一份独立分配的 16 KiB 字符串，总计 `128 × 2 × 16 KiB = 4 MiB` 名义载荷。所有对象建立弱引用。对象无析构钩子，无共享载荷，观测代码仅用瞬时的弱引用读取，无跨阶段强引用。
- 基线 `A → B`，对照增加 `B → A`。每对对象在移除对外强引用时保留相同的拓扑，其余输入和操作顺序一致。

## 机制观测和预期

依次记录初始空状态、分配完成且保留强引用、`unset()` 移除最后一组外部强引用后、一次 `gc_collect_cycles()` 后。两组分别执行相同的四个阶段。记录每阶段存活的弱引用数量、`gc_status()` 的 `roots`、`runs`、`collected` 和 `threshold`，保留显式收集的返回值。

| 阶段 | 无环 `A → B` | 成环 `A ↔ B` |
| --- | --- | --- |
| 分配完成 | 256 个对象均存活 | 256 个对象均存活 |
| 移除外部强引用后 | 0 个对象存活，引用计数归零触发释放 | 256 个对象仍存活，出现循环候选根，尚未触发自动回收 |
| 主动循环收集后 | 0 个对象存活，目标对象此前已释放 | 0 个对象存活，循环收集有正的回收计数，候选根处理后回落 |

每阶段同时记录 `memory_get_usage(false)`、`memory_get_usage(true)` 和 `/proc/self/smaps_rollup` 中的 `Rss`，统一字节口径并保留内核原始行。`false` 记录 PHP 分配器当前用于脚本的字节，`true` 包含分配器仍保留的内存，RSS 描述整个进程的驻留页。主观察完成后，两组各执行一次 `gc_mem_caches()`，记录返回值和前后内存读数，说明对象已释放后是否还有分配器缓存可回收。RSS 的变化幅度受映射和分配器状态影响，按实测记录，无固定降幅门槛。

在拓扑、外部引用释放和 `runs` 均已核实的条件下，若无环对象在 `unset()` 后仍存活、成环对象在未运行回收时已消失，或显式回收后成环对象仍存活，则推翻预期。如果出现提前自动 GC、观测代码保留强引用、弱引用数量不符或失去有效内存读数，记录异常并补足对应证据。以弱引用计数计算对象数；PHP 8.4 的 `gc_collect_cycles()` 返回值还可能包括间接释放的字符串，禁止将其直接换算成环数。

## 复跑口径

实施者记录空环境首跑及同容器 `reset → seed → run`，每次每组均启动新的 CLI 进程。独立审核员从新容器执行一次 `up → seed → run → down`，核实对象存活数、GC 状态变化、每轮构造规模与采样一致性。保留环境、PID、原始状态和项目清理记录。此题范围为 PHP 8.4.28 的显式循环回收及小型合成对象图。真实常驻服务长期内存增长、自动 GC 阈值调优和暂停性能需另做对照。[循环回收](https://www.php.net/manual/en/features.gc.collecting-cycles.php) · [GC 状态](https://www.php.net/manual/en/function.gc-status.php) · [GC 回收数量](https://www.php.net/manual/en/function.gc-collect-cycles.php) · [内存统计](https://www.php.net/manual/en/function.memory-get-usage.php) · [分配器缓存](https://www.php.net/manual/en/function.gc-mem-caches.php)
