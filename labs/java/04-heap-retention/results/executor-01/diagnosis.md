# Java 04 首轮中断记录

实施者 `java-04-executor` 核查到恢复阶段有两个实施写者同时使用同一个工作树和 `executor-01`。工作树出现了两套 Java 源码，入口脚本发生覆盖，日志被并发写入。`fresh.txt` 既有 Python 采集器输出也有 `+zsh` 追踪，并包含 NUL 字节。该轮没有形成可归属到一份实现的完整数据。

从首轮原件提取的命令结果如下。

```text
$ ./run.sh seed
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
BlockingIOError: [Errno 35] Resource temporarily unavailable
exit=1
$ ./run.sh down
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
BlockingIOError: [Errno 35] Resource temporarily unavailable
exit=1
```

恢复时 `jps -l` 仅列出查询进程。经用户指定唯一写者后，使用 `mktemp` 创建本机恢复目录 `backend-lab-java04-recovery.8UEpUlo4`，以 SHA-256 和文件模式核对 23 个原件与备份一致。备份保留两套 Java 源码、冲突入口、方向计划、首轮日志及临时状态。以下摘要用于定位原件。

| 原件 | SHA-256 |
| --- | --- |
| `fresh.txt` | `9f6e0b94a15b849f52b9f7a13a7e0880619d97f00c7f87d07c6369958a3037cd` |
| `cleanup.txt` | `6df7a56f1f850e103e008ed5d3e804183a618d4def18bb9d4b0e707a524478c4` |
| `environment.txt` | `beefc9b1d2d899118cbb3a619907f1938a83aee710d2d014caf8512a7b309f21` |
| 冲突现场的 `run.py` | `c93177d9490c6c6176d37120360e1495416b963d766bc0f8ff25eceb6a129028` |

冲突文件和首轮临时状态已移出工作树。新的正式轮使用 `executor-02`，从不存在 `.lab-data` 的环境运行。
