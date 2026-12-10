# PHP 03 独立审核

审核员 `php-03-auditor`，2026-12-10（UTC+8）。设计提交 `76b6b68`，受审实现 `8b7e07d957b6e195d7fc69b4faaa690d63f9c641`。按设计从新容器独立执行一轮 `up → seed → run → down`，通过静态审查与作者原始输出核对同容器复位。[预注册设计](../design.md) · [独立复跑](auditor-01/replay.txt)

decision PASS

## 静态审查

- 无环及成环组分别以相同的 CLI 参数启动独立进程，共用同一份 `seed` 输入。两组各构造 128 对 `Node`，每个节点由单独的 `str_pad()` 创建 16 KiB 载荷，名义总量 `128 × 2 × 16,384 = 4,194,304 B`。每组都有 `A → B`，只有成环组添加 `B → A`。节点无析构钩子，变量和采样顺序一致。[编排](../compose.yaml) · [五步入口](../run.sh) · [实验实现](../experiment.php#L50)
- 每对节点构造后仅将 A 存入 `$owners`。移除循环末尾的 `$left` 与 `$right` 后，`unset($owners)` 移除剩余外部强引用。弱引用数组持有包装器，`get()` 获得的目标对象只用于当次判空，生命周期止于该表达式。采样保存计数和内存标量，没有跨阶段目标强引用。[采样](../experiment.php#L17) · [引用移除](../experiment.php#L72) · [PHP WeakReference](https://www.php.net/manual/en/class.weakreference.php)
- `reset` 仅删除 tmpfs 输入文件并检查已删除，`seed` 重建同一份输入，每轮两个 PHP 进程均重新启动。README 提供完整入口、预期、证伪条件及版本边界。语法检查通过。[复位实现](../experiment.php#L109) · [实验 README](../README.md) · [独立环境](auditor-01/environment.txt)

## 独立复跑

12:32 启动前 `lab-php` 容器、网络和卷均为空，宿主机一分钟负载为 1.91。采样时运行容器仅有本题 CLI，采样后宿主机一分钟负载为 1.92。Docker Engine 为 29.4.2，Compose 为 v5.1.3，容器内核为 Linux 6.12.76-linuxkit aarch64。镜像摘要与设计一致，cgroup 实际限额为 1 CPU、256 MiB，容器网络模式为 `none`，无宿主端口。PHP 8.4.28 CLI 就绪输出确认 `memory_limit=128M`、GC 开启、CLI OPcache 关闭、`USE_ZEND_ALLOC=1`，输入初始不存在。审核容器 `851630d37c2e` 区别于作者容器 `7e2610037c84`。[环境与容器身份](auditor-01/environment.txt) · [有效 PHP 配置](auditor-01/replay.txt)

| 观测值（分配完成 → 移除外部强引用 → 显式循环收集） | 无环组 PID 49 | 成环组 PID 55 |
| --- | --- | --- |
| 弱引用包装器数量 | 256 → 256 → 256 | 256 → 256 → 256 |
| 目标对象存活数 | 256 → 0 → 0 | 256 → 256 → 0 |
| `roots` | 512 → 257 → 256 | 512 → 513 → 256 |
| `runs` | 0 → 0 → 1 | 0 → 0 → 1 |
| `collected` | 0 → 0 → 0 | 0 → 0 → 512 |
| `gc_collect_cycles()` 返回值 | 0 | 512 |

两组各阶段的 `threshold` 为 10,001，移除外部强引用时 `runs=0`。无环组在该步的释放与引用计数归零一致，成环组的释放与之后 `runs` 加一、候选根回落同时出现。PHP 8.4 的收集返回值可计入间接释放的字符串，512 与 256 个节点加 256 份独立字符串相符。目标对象数取自逐一检查的弱引用。[独立复跑](auditor-01/replay.txt) · [PHP 回收计数变更记录](https://www.php.net/manual/en/function.gc-collect-cycles.php)

显式 GC 后两组所有目标已释放，主采样的 `roots` 仍为 256。独立补充探针先销毁所有目标并清空候选，再仅遍历 256 个包装器，`roots` 从 0 增到 256。第二次清空后，逐个调用 `get()` 也得到 `alive=0` 和 `roots=256`。删除包装器数组后计数归零。这解释了包装器遍历如何贡献候选，`roots` 反映进程内整个候选缓冲区。[独立候选根探针](auditor-01/roots-probe.txt) · [作者候选根探针](executor-01/roots-probe.txt) · [PHP 8.4.28 GC 实现](https://github.com/php/php-src/blob/php-8.4.28/Zend/zend_gc.c)

## 内存与作者复位核验

| 独立复跑步骤 | PHP 已用变化（B） | Zend 向系统保留变化（B） | 进程 RSS 变化（B） |
| --- | ---: | ---: | ---: |
| 无环移除外部强引用 | −5,265,976 | −2,097,152 | −2,097,152 |
| 成环移除外部强引用 | −2,616 | 0 | 0 |
| 无环显式收集 | +160 | 0 | 0 |
| 成环显式收集 | −5,263,200 | −2,097,152 | −2,097,152 |
| 两组各调用一次 `gc_mem_caches()` | 0 | 0 | 0 |

成环组显式收集时，PHP 已用从 5,713,456 B 降到 450,256 B，Zend 保留从 6,291,456 B 降到 4,194,304 B。原始 RSS 从 29,496 kB 降到 27,448 kB，分别乘 1024 得 30,203,904 B 和 28,106,752 B。对象数已为零时，Zend 仍保留 4 MiB，进程 RSS 还包含其他驻留映射。两组 `gc_mem_caches()` 返回 77,824 B，紧邻采样的三项读数均持平。这一步记录了 Zend 缓存回收及三种口径的实测响应，RSS 幅度按设计无固定门槛。[复跑内存与原始 RSS](auditor-01/replay.txt) · [PHP 内存统计](https://www.php.net/manual/en/function.memory-get-usage.php) · [Zend 缓存回收](https://www.php.net/manual/en/function.gc-mem-caches.php)

Python 逐条复算作者首跑、作者复位和独立复跑的 6 个 CLI 样本及 32 条原始 RSS 行（含两次就绪采样）。作者首跑和复位前后容器 ID、启动时间一致，复位输出 `seed_present=no`，重新播种后各运行新进程（PID 43/49 → 67/73）。三轮的存活、GC 状态和 Zend 内存变化一致，RSS 绝对值存在少量漂移。独立审核容器的 PID 49 与作者首跑在不同容器内重复，容器身份以 Docker ID 和启动时间为准。[作者首跑](executor-01/fresh.txt) · [作者复位](executor-01/after-reset.txt) · [逐组复算](auditor-01/verification.txt)

## 教学有效性

达到 L2。同规模载荷和相同的强引用移除操作下，GC 运行次数和弱引用存活数共同区分了即时释放与循环收集。明确的 `runs=0` 排除了提前自动收集，补充探针解释了显式收集后仍有候选根，三项内存读数显示对象生命周期、Zend 保留和 RSS 各自的变化。本结论适用于 PHP 8.4.28、Zend 分配器和无析构钩子的双节点合成图。自动 GC 阈值调优、暂停时间和常驻进程的长期内存需另行实测。[设计判据](../design.md#机制观测和预期) · [实验局限](../README.md#局限)

## 清理与检查

- `./run.sh up`、`seed`、`run`、`down` 均退出 0。清理后 Compose 服务清单与按项目标签查询的容器、网络、卷均为空，容器 tmpfs 随容器释放。运行时 `docker port` 无映射。[复跑](auditor-01/replay.txt) · [清理](auditor-01/cleanup.txt) · [端口](auditor-01/environment.txt)
- 容器内 `php -l /lab/experiment.php`、`sh -n run.sh`、独立候选根探针及 Python 复算均退出 0。新归档的命令输出仅去除行尾空白。[语法检查](auditor-01/environment.txt) · [候选根](auditor-01/roots-probe.txt) · [复算](auditor-01/verification.txt)
- `python3 scripts/lab.py --base 8b7e07d`、`git diff --check` 均退出 0。
