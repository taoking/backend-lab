<?php

declare(strict_types=1);

require __DIR__ . '/fixtures.php';

function cacheStatus(): array
{
    $status = opcache_get_status(true);
    if ($status === false || !$status['opcache_enabled']) {
        throw new RuntimeException('内存 OPcache 未启用');
    }
    return $status;
}

function snapshot(): array
{
    clearstatcache(true, TARGET);
    $disk = null;
    if (is_file(TARGET)) {
        $disk = [
            'mtime' => filemtime(TARGET),
            'sha256' => hash_file('sha256', TARGET),
            'inode' => fileinode(TARGET),
        ];
    }
    $status = cacheStatus();
    return [
        'disk' => $disk,
        'target' => $status['scripts'][TARGET] ?? null,
        'wasted_memory' => $status['memory_usage']['wasted_memory'],
    ];
}

function installFixture(string $version): void
{
    // 临时文件与目标同目录。先写内容和 mtime，再用 rename 原子替换。
    $temp = tempnam(dirname(TARGET), '.release-');
    if ($temp === false) {
        throw new RuntimeException('无法创建同目录临时文件');
    }
    try {
        if (!copy(fixture($version), $temp) || !touch($temp, MTIMES[$version]) || !rename($temp, TARGET)) {
            throw new RuntimeException("发布 $version 失败");
        }
    } finally {
        if (is_file($temp)) {
            unlink($temp);
        }
    }
}

header('Content-Type: application/json');
header('Cache-Control: no-store');

try {
    $action = $_GET['action'] ?? 'inspect';
    $method = in_array($action, ['inspect', 'execute'], true) ? 'GET' : 'POST';
    if ($_SERVER['REQUEST_METHOD'] !== $method) {
        throw new RuntimeException("此操作要求 $method");
    }

    $status = cacheStatus();
    $identity = [
        'hostname' => gethostname(),
        'master_pid' => posix_getppid(),
        'worker_pid' => getmypid(),
    ] + array_intersect_key($status['opcache_statistics'], array_flip([
        'start_time', 'last_restart_time', 'oom_restarts', 'hash_restarts', 'manual_restarts',
    ]));
    $config = [];
    foreach ([
        'enable', 'enable_cli', 'validate_timestamps', 'revalidate_freq', 'file_update_protection',
        'file_cache', 'file_cache_only', 'enable_file_override', 'jit', 'jit_buffer_size',
    ] as $option) {
        $config[$option] = ini_get("opcache.$option");
    }

    // 执行样本先读取磁盘内容与缓存条目，再 require 固定的绝对路径。
    $before = snapshot();
    $result = [
        'sapi' => PHP_SAPI,
        'php' => PHP_VERSION,
        'identity' => $identity,
        'config' => $config,
        'jit' => $status['jit'],
        'path' => TARGET,
        'before' => $before,
    ];

    switch ($action) {
        case 'inspect':
            break;
        case 'seed':
            if ($before['disk'] !== null) {
                throw new RuntimeException('目标仍在磁盘或缓存中，请先执行 reset');
            }
            installFixture('v1');
            break;
        case 'execute':
            if ($before['disk'] === null) {
                throw new RuntimeException('目标文件缺失');
            }
            $result['executed'] = require TARGET;
            break;
        case 'publish':
            installFixture('v2');
            break;
        case 'invalidate':
            $result['invalidate_return'] = opcache_invalidate(TARGET, true);
            break;
        case 'reset':
            // 先使缓存条目失效，再删除发布文件。保留 FPM master 和其余缓存。
            $result['invalidate_return'] = $before['target'] === null ? null : opcache_invalidate(TARGET, true);
            $result['removed'] = $before['disk'] === null ? null : unlink(TARGET);
            break;
        default:
            throw new RuntimeException('未知操作');
    }

    if ($action !== 'inspect') {
        $result['after'] = snapshot();
    }
    // 状态列表仍可保留失效条目的统计。只在控制操作后检测可用性，
    // 避免 opcache_is_script_cached() 在首次发布访问前触发时间戳校验。
    if (in_array($action, ['seed', 'invalidate', 'reset'], true)) {
        $result['is_script_cached'] = opcache_is_script_cached(TARGET);
    }
    echo json_encode($result, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES), "\n";
} catch (Throwable $error) {
    http_response_code(500);
    echo json_encode(['error' => $error->getMessage(), 'sample' => $result ?? null], JSON_UNESCAPED_UNICODE), "\n";
}
