# PHP · 03 Zend 引用计数与循环回收

Zend 在强引用计数归零时释放无环对象，成环对象的内部引用则让计数留在零以上，等待循环收集器判断整环是否可达。每组 `128 × 2 = 256` 个对象携带 `256 × 16 KiB = 4 MiB` 名义载荷。两轮实测中，无环组在 `unset()` 后存活数归零，成环组的 256 个对象直到显式 GC 才释放。[首跑](results/executor-01/fresh.txt) · [复位重跑](results/executor-01/after-reset.txt)

[运行前设计](design.md)定义了 L2 对照。用 `WeakReference` 观察对象存活，用 `gc_status()` 记录候选根与 GC 是否运行，再看 Zend 内存和进程 RSS 的变化。

## 环境和代码

[Compose](compose.yaml) 固定 PHP `8.4.28` 镜像及摘要，使用 Linux arm64、1 CPU、256 MiB。容器保持运行，每组单独启动全新的 PHP CLI 进程，参数为 `memory_limit=128M`、`zend.enable_gc=1`、`opcache.enable_cli=0`，使用 Zend 内存分配器。容器禁用网络，运行时只将输入参数写入容器内的 tmpfs。`up` 通过同一 PHP CLI 入口读取有效设置、GC 状态和 `/proc/self/smaps_rollup` 来确认就绪。[环境实录](results/executor-01/environment.txt)

[实验代码](experiment.php)在两组各建 128 对 `Node`，每个对象独立分配一份带编号的 16 KiB 字符串。两组都用外部数组持有每对的 A，A 持有 B。成环组再增加 `B → A`。每个节点创建一个弱引用，构造结束时释放两个循环变量，随后用 `unset($owners)` 移除剩余外部强引用。每次 `WeakReference::get()` 返回的对象只用于当次判空。

## 运行命令

```sh
cd labs/php/03-zend-cycle-gc
./run.sh up
./run.sh seed      # 写入每组相同的构造参数
./run.sh run       # 依次启动无环和成环 CLI 进程
./run.sh reset     # 移除输入参数，保留容器
./run.sh seed
./run.sh run
./run.sh down
```

## 预期现象

分配后两组均存活 256 个对象。`unset()` 后且 `runs` 仍为零时，无环组存活数应为零，成环组应仍为 256。显式收集后两组存活数均应为零，成环组此次 `gc_collect_cycles()` 返回正数，`roots` 回落。若任一存活序列在输入、引用释放和 `runs` 确认有效时相反，即推翻预期。若提前触发自动 GC、弱引用数量错误或读不到内存指标，应先补齐证据。[预注册判据](design.md#机制观测和预期)

## 真实运行结果

2026-12-10 在 Docker 29.4.2、Compose v5.1.3、Linux 6.12.76 arm64 运行。首跑两组 PID 分别为 43、49，复位后为 67、73。容器 ID 与启动时间在复位前后相同，输入从 `seed_present=no` 重新构造。下表给出两轮一致的结果。[首跑](results/executor-01/fresh.txt) · [复位重跑](results/executor-01/after-reset.txt) · [清理](results/executor-01/cleanup.txt)

| 组别 | 存活数（分配 → `unset` → 显式收集） | `roots`（同一顺序） | `runs`（同一顺序） | 显式收集返回值及 `collected` 增量 |
| --- | --- | --- | --- | ---: |
| 无环 `A → B` | 256 → 0 → 0 | 512 → 257 → 256 | 0 → 0 → 1 | 0 |
| 成环 `A ↔ B` | 256 → 256 → 0 | 512 → 513 → 256 | 0 → 0 → 1 | 512 |

内存使用如下。`php_used_bytes` 对应 `memory_get_usage(false)`，`php_real_bytes` 对应 `memory_get_usage(true)`。`rss_bytes` 来自同 PID 的 `/proc/self/smaps_rollup`，按内核 `Rss` 原始行的 `kB × 1024` 换算。[原始 RSS 和内存读数](results/executor-01/fresh.txt) · [PHP 内存统计](https://www.php.net/manual/en/function.memory-get-usage.php)

| 首跑进程快照 | PHP 已用（B） | Zend 向系统保留（B） | 进程 RSS（B） |
| --- | ---: | ---: | ---: |
| 两组初始 | 417,272 | 2,097,152 | 25,706,496 |
| 两组分配后 | 5,716,072 | 6,291,456 | 30,191,616 |
| 无环 `unset` 后 | 450,096 | 4,194,304 | 28,094,464 |
| 成环 `unset` 后 | 5,713,456 | 6,291,456 | 30,191,616 |
| 两组显式收集后 | 450,256 | 4,194,304 | 28,094,464 |

每轮两组在目标对象都已释放后各调用一次 `gc_mem_caches()`，均返回 `77,824 B`，该步三项内存读数均持平。复位重跑的成环组 RSS 整体较首跑低 `4,096 B`，各阶段变化方向一致。[首跑](results/executor-01/fresh.txt) · [复位重跑](results/executor-01/after-reset.txt) · [Zend 内存缓存](https://www.php.net/manual/en/function.gc-mem-caches.php)

## 原理和排障

- `unset($owners)` 让无环组的 A 归零，销毁 A 又释放它对 B 的引用，所以 B 也归零。成环组每个节点都还有另一节点指向它，`runs=0` 时仍有 256 个对象可从弱引用读到。显式 GC 发现这些相互引用的节点已从外部不可达，回收后弱引用读到 `null`。PHP 8.4 的收集计数可包含间接释放的字符串。`512` 与本实验的 256 个对象及 256 份载荷相符，存活数以弱引用为准。[首跑](results/executor-01/fresh.txt) · [PHP 循环回收](https://www.php.net/manual/en/features.gc.collecting-cycles.php) · [GC 返回口径](https://www.php.net/manual/en/function.gc-collect-cycles.php)
- `roots` 是进程内循环收集候选的总数。补充探针在 256 个目标均已销毁后，从 `roots=0` 开始，单纯遍历 256 个 `WeakReference` 包装器便产生 `roots=256`，移除包装器后归零。这解释了正式采样显式收集后仍记录到 256 个候选而目标存活数已为零。[候选根补充探针](results/executor-01/roots-probe.txt)
- 成环组显式回收后，PHP 已用内存减少 `5,713,456 − 450,256 = 5,263,200 B`，RSS 减少 `2,097,152 B`。Zend 仍向系统保留 4 MiB，RSS 还包含共享库等进程映射。排查常驻 worker 时，可把同 PID 的对象存活、PHP 已用、Zend 保留和 RSS 放到同一条时间线上，判断增长出现在对象生命周期、分配器还是进程映射这一层。[首跑](results/executor-01/fresh.txt)

## 局限

结论限 PHP `8.4.28`、Zend 分配器、无析构钩子的 128 个双节点合成对象图。采样读取和弱引用包装器本身也占用内存并影响候选计数，RSS 绝对值受容器和进程映射影响。实验覆盖显式收集与一次缓存回收。常驻服务长期内存增长、自动 GC 阈值、暂停耗时和其他版本的结果需另行测量。

## 面试要点

- **`unset()` 何时马上释放对象？** 无环且最后一条强引用移除时可立即释放。互相持有的对象在本题中继续存活，直到循环 GC 发现它们不可达。[两组存活序列](results/executor-01/fresh.txt)
- **`roots` 和 `collected` 可以直接当作对象或环的数量吗？** 候选缓冲区可包含本实验的弱引用包装器，PHP 8.4 的收集计数也可计入间接释放的载荷。这里用 256 个弱引用逐个确认对象存活。[主实验](results/executor-01/fresh.txt) · [候选根补充探针](results/executor-01/roots-probe.txt)
- **对象已释放，为什么 RSS 仍高于初始值？** Zend 可能保留可用于后续分配的内存，RSS 还统计该进程的其他驻留页。把 RSS 持平直接解释为对象仍存活，容易误判。[内存三项采样](results/executor-01/fresh.txt)
