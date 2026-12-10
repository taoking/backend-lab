# PHP 04 · Octane 请求对象生命周期独立审核

decision PASS

审核员 `php-04-auditor` 于 2026-12-10（UTC+8）审核冻结设计 `0ee163b` 与实施提交 `09c7e78`。正式复跑执行一次 `up → seed → run → down`。从三笔原始 HTTP 响应独立复算，持有组旧读 `2/3`，逐次传入组旧读 `0/3`，三个样本均符合预注册引用关系。复位按确定性结论的审核口径检查实施者实录及入口代码。[冻结设计](../design.md) · [独立实录](auditor-01/replay.txt#L106) · [独立复算](auditor-01/recompute.txt)

## 静态审查与变量控制

- 两组都是同一个 `RequestReader` 类的 singleton，构造时只切换 `retainFirst`。两组在一个 HTTP 请求内按同样顺序取得同一个当前对象，再以相同逻辑从实际读取对象取合成头。保持首次对象活跃的强引用位于持有组的 `first` 属性，记录首笔样本的观测器只存弱引用。`/ready` 只读 PID 和启动标记，采样服务调用序号从 1 起步。[绑定](../app/LabServiceProvider.php) · [读取](../app/RequestReader.php) · [路由](../routes/web.php)
- 实际镜像内的 Octane `ApplicationFactory::warm()` 解析 `octane.warm` 中的条目，`Worker::handle()` 浅克隆应用容器后交给 `ApplicationGateway`。默认 `RequestReceived` 监听链将当前事件对象绑定到 root 与 sandbox。实现保留该监听链，把观测器附加在末尾。观测器在 `make()` 前核对两组已解析，再记录两个容器中的服务是否为同一对象，交给路由的是标记、数字 ID 与严格相等性等标量证据。[锁定版本源码定位](auditor-01/verification.txt) · [监听顺序](../config/octane.php) · [追踪](../app/WorkerObservation.php)
- 五步入口与设计一致。客户端检查 HTTP 状态、唯一标记、worker、容器重绑定、两组服务身份和引用关系。来源无法确认时报告 `INVALID`，来源确认且读值违背矩阵则报告 `CONTRADICTED`。README 可从首轮、复位和失败归档定位各项读数，生产排障和面试结论限于根容器预解析的服务和首次调用捕获。[入口](../run.sh) · [客户端](../client.py) · [实验说明](../README.md)

## 干净环境与独立复算

macOS arm64、Docker Server 29.4.2、Compose v5.1.3，容器为 Linux aarch64。实测 PHP 8.4.28 CLI 加载 `pcntl` 与 `sockets`，Laravel 13.46.0、Octane 2.27.0、RoadRunner 3.3.2。三个基础镜像摘要符合 Dockerfile，Composer lock 的 SHA-256 与作者一致，在容器内取到的四个框架及 RoadRunner PHP 包版本和提交引用均与锁文件一致。复跑复用了构建层缓存。运行时实测配额 1 CPU、512 MiB，HTTP 只映射至 `127.0.0.1:13702`，RPC 在容器内回环。种子使用容器 tmpfs。快照显示实验期间仅本题容器在运行，宿主短周期负载约 2.33，本题以确定性关系为判据。[运行环境](auditor-01/environment.txt) · [启动日志](auditor-01/container-logs.txt)

正式容器 `08b6467b821d…` 与实施者 `209d79188c10…` 不同。独立轮次的 `rr workers` 在采样前后各列出一个 `ready` HTTP worker，容器内 PID 均为 `20`，与三笔响应一致，`EXECS` 从 1 到 4。实施首轮也恰好用了 PID 20，启动标记为 `a8a22e14c7d1e786`。独立轮为 `3bc1ce48ea0b59e1`，两臂的服务标记也与实施首轮及复位轮均不同。[容器与进程身份](auditor-01/environment.txt#L61) · [跨轮复算](auditor-01/recompute.txt)

| 独立样本 | 严格等于两处绑定及路由注入的当前对象 | 持有组实际读取对象 | 传入组实际读取对象 |
| --- | --- | --- | --- |
| A（第 1 次） | A，ID 1257 | A，ID 1257，首次且当前 | A，ID 1257，首次且当前 |
| B（第 2 次） | B，ID 1253 | A，ID 1257，首次 | B，ID 1253，当前 |
| C（第 3 次） | C，ID 1264 | A，ID 1257，首次 | C，ID 1264，当前 |

Python 从 HTTP 状态行和 JSON 独立复算，逐笔检查 RR PID、两处绑定的严格引用、路由当前注入、两组已解析且同一服务、调用序号和实际读取来源。每笔 root、sandbox 均为不同对象，root ID 为 14。持有组实例 ID 1238、标记 `a394a700767a88c4`，传入组 ID 1239、标记 `5178e571ea858033`，各自在三个样本、两个容器与路由之间一致。旧读由实际标记逐笔比较得 `(0+1+1)/3`、`(0+0+0)/3`，计算过程直接读取 JSON，独立于实验客户端的汇总行。[B 的原始响应](auditor-01/replay.txt#L115) · [逐笔计算](auditor-01/recompute.txt)

## 教学有效性

L2 门禁通过。以 B 为例，root 14 和 sandbox 1358 绑定的都是 B 对象 1253，两组仍复用各自已预解析的服务。持有组实际读取 ID 1257，与首次样本严格相等、与当前对象严格不等；传入组读取 ID 1253，与当前对象严格相等。这组内部信号定位旧值来自已共享服务的属性引用，解释了容器重绑定和服务旧读为何会同时出现。A 上两组读取同一对象符合首次调用的判据，B、C 同时发生对象身份和标记分流。跨 worker 的数字对象 ID 可重复，身份由严格引用、启动标记和服务标记共同核对。[原始样本](auditor-01/replay.txt#L109) · [对应版本重绑定实现](auditor-01/verification.txt)

适用范围为单 RoadRunner HTTP worker、根容器预解析 singleton、首次业务调用捕获。样本用于验证引用身份。仅在请求沙箱内解析、启动期捕获、多 worker、其他 Octane 后端，以及内存与延迟均在本题范围之外。[设计范围](../design.md#复跑口径和范围)

## 复位、失败与清理

- 实施者首跑 A、B、C 与复位 D、E、F 经原始 JSON 复算均为旧读 `2/3`、`0/3`。复位使用 RoadRunner RPC，保留容器 ID、容器启动时间、镜像和 RoadRunner 主进程。PHP worker PID 从 20 变为 102，启动标记和两个服务标记更换，D/E/F 计数从 1 起步，持有组严格比较确认读的是首笔 D。`reset` 等到新启动标记出现后清除旧种子并标记复位，由 `seed` 写入 D、E、F。[实施首跑](executor-02/fresh.txt#L671) · [同容器复位](executor-02/after-reset.txt) · [独立复算](auditor-01/recompute.txt)
- 实施首批构建因 `roadrunner/goridge` 与 `roadrunner/worker` 缺少 `ext-sockets` 失败，没有 HTTP 样本。修复后在同一锁定 PHP 基础层编译 `pcntl`、`sockets`，依赖安装和正式 CLI 共用该层。实施成功批次保留了 Composer 平台检查，独立环境确认扩展已加载。[失败原始输出](executor-01/fresh.txt#L66) · [修复后的构建](executor-02/fresh.txt#L604) · [独立扩展记录](auditor-01/environment.txt#L118)
- 审核预检容器 `009e991e353d…` 已启动。采集外层脚本的标准输入被 `compose exec -T` 提前读到末尾，预检因此止于 worker 清单并清理，未执行 `seed` 或采样。正式轮隔离子命令标准输入并创建新容器。静态源码定位先保留了两次未匹配到预期符号的搜索，随后在同一镜像的只读容器中定位到默认监听数组和绑定方法。构建输出的行尾空白已清理，响应 JSON 与实测读数完整保存。[预检实录](auditor-01/preflight/replay.txt) · [预检清理](auditor-01/preflight/cleanup.txt) · [源码检查](auditor-01/verification.txt)
- 正式 `down` 后 Compose 项目的容器、网络和卷清单为空，`lsof` 无监听且回环 TCP 探针返回 `ECONNREFUSED`。只读源码检查容器退出后再次核对，相同资源仍为空。[最终清理](auditor-01/cleanup.txt)

## 提交前检查

- 五步入口中的 `./run.sh up`、`./run.sh seed`、`./run.sh run`、`./run.sh down` 在正式独立采样中均退出 0。RoadRunner 清单、容器检查与原始 JSON 复算符合预注册关系。[复跑](auditor-01/replay.txt) · [环境](auditor-01/environment.txt) · [复算](auditor-01/recompute.txt) · [清理](auditor-01/cleanup.txt)
- `sh -n run.sh`、Python 对 `client.py` 的 `compile()`、`docker compose -p lab-php -f compose.yaml config --quiet`、容器内七个 PHP 入口文件 `php -l` 全部通过。[检查实录](auditor-01/verification.txt)
- `python3 scripts/lab.py`、`python3 scripts/lab.py --base 09c7e78` 和 `git diff --cached --check` 均通过。
