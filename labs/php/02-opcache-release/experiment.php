<?php

declare(strict_types=1);

require __DIR__ . '/fixtures.php';

const GROUPS = ['unchecked' => '0', 'checked' => '1'];

function expect(bool $condition, string $message): void
{
    if (!$condition) {
        throw new RuntimeException($message);
    }
}

function sample(string $action, string $phase): array
{
    static $identities = [];
    $samples = [];
    foreach (GROUPS as $group => $validate) {
        $method = in_array($action, ['inspect', 'execute'], true) ? 'GET' : 'POST';
        $url = "http://nginx:8080/$group/probe?action=$action";
        $context = stream_context_create(['http' => [
            'method' => $method,
            'timeout' => 5,
            'follow_location' => 0,
            'ignore_errors' => true,
        ]]);
        echo "[$phase] $method $url\n";
        $raw = file_get_contents($url, false, $context);
        expect($raw !== false, "$group HTTP 请求失败");
        $status = http_get_last_response_headers()[0];
        echo "$status\n", $raw;
        expect(str_starts_with($status, 'HTTP/1.1 200 '), "$group HTTP 响应异常");
        $data = json_decode($raw, true, flags: JSON_THROW_ON_ERROR);

        expect($data['sapi'] === 'fpm-fcgi' && $data['php'] === '8.4.28', "$group 运行时不符");
        expect($data['path'] === TARGET, "$group 路径不符");
        expect($data['config'] === [
            'enable' => '1', 'enable_cli' => '0', 'validate_timestamps' => $validate,
            'revalidate_freq' => '0', 'file_update_protection' => '0', 'file_cache' => '',
            'file_cache_only' => '0', 'enable_file_override' => '0', 'jit' => 'disable',
            'jit_buffer_size' => '0',
        ] && $data['jit']['enabled'] === false, "$group 有效 OPcache 配置不符");

        $identities[$group] ??= $data['identity'];
        expect($identities[$group] === $data['identity'], "$group FPM 或缓存身份发生变化");
        $samples[$group] = $data;
    }
    expect($identities['unchecked']['hostname'] !== $identities['checked']['hostname'], '两组共用容器身份');
    return $samples;
}

function expectDisk(array $state, string $version): void
{
    $disk = $state['disk'];
    expect(
        $disk !== null && $disk['mtime'] === MTIMES[$version]
        && $disk['sha256'] === hash_file('sha256', fixture($version)),
        "磁盘摘要或 mtime 与 $version 不符"
    );
}

function expectTarget(array $state, int $hits, ?int $mtime): void
{
    $target = $state['target'];
    expect(
        $target !== null && $target['full_path'] === TARGET && $target['hits'] === $hits
        && ($target['timestamp'] ?? null) === $mtime,
        "目标缓存条目、命中计数或时间戳不符（期望 hits={$hits}）"
    );
}

function runExperiment(): void
{
    foreach (sample('execute', 'cold-v1') as $group => $data) {
        expectDisk($data['before'], 'v1');
        expect($data['executed'] === 'v1', "$group 首次执行未返回 v1");
        expectTarget($data['after'], 0, $group === 'checked' ? MTIMES['v1'] : null);
    }
    foreach (sample('execute', 'warm-v1') as $group => $data) {
        expectDisk($data['before'], 'v1');
        expect($data['executed'] === 'v1', "$group 暖请求未返回 v1");
        expectTarget($data['before'], 0, $group === 'checked' ? MTIMES['v1'] : null);
        expectTarget($data['after'], 1, $group === 'checked' ? MTIMES['v1'] : null);
    }
    foreach (sample('publish', 'replace-v1-with-v2') as $group => $data) {
        expectDisk($data['before'], 'v1');
        expectDisk($data['after'], 'v2');
        expect($data['before']['disk']['inode'] !== $data['after']['disk']['inode'], "$group 无替换 inode 证据");
        expect($data['before']['target'] === $data['after']['target'], "$group 替换操作更改了缓存");
    }
    foreach (sample('execute', 'first-after-publish') as $group => $data) {
        expectDisk($data['before'], 'v2');
        $checked = $group === 'checked';
        expectTarget($data['before'], 1, $checked ? MTIMES['v1'] : null);
        $expectedVersion = $checked ? 'v2' : 'v1';
        expect($data['executed'] === $expectedVersion, "$group 已验证旧缓存和磁盘 v2，但实跑版本与设计预期不符");
        expectTarget($data['after'], $checked ? 0 : 2, $checked ? MTIMES['v2'] : null);
    }
    foreach (sample('invalidate', 'forced-invalidate') as $group => $data) {
        expectDisk($data['before'], 'v2');
        expect(
            $data['invalidate_return'] === true && $data['is_script_cached'] === false
            && $data['after']['wasted_memory'] > $data['before']['wasted_memory'],
            "$group 显式失效未使目标缓存不可用"
        );
    }
    foreach (sample('execute', 'first-after-invalidate') as $group => $data) {
        expectDisk($data['before'], 'v2');
        expect($data['executed'] === 'v2', "$group 显式失效后未执行 v2");
        expectTarget($data['after'], 0, $group === 'checked' ? MTIMES['v2'] : null);
    }
}

try {
    switch ($argv[1] ?? '') {
        case 'ready':
            sample('inspect', 'ready');
            break;
        case 'seed':
            foreach (sample('seed', 'seed-v1') as $group => $data) {
                expectDisk($data['after'], 'v1');
                expect($data['is_script_cached'] === false, "$group seed 后不应有可用的目标缓存");
            }
            break;
        case 'run':
            runExperiment();
            break;
        case 'reset':
            foreach (sample('reset', 'reset') as $group => $data) {
                expect(
                    $data['is_script_cached'] === false && $data['after']['disk'] === null
                    && ($data['before']['disk'] === null || $data['removed'] === true)
                    && ($data['before']['disk'] === null || $data['before']['target'] === null
                        || $data['invalidate_return'] === true),
                    "$group reset 未清空目标"
                );
            }
            break;
        default:
            throw new RuntimeException('未知命令');
    }
    echo "$argv[1] OK\n";
} catch (Throwable $error) {
    fwrite(STDERR, $error->getMessage() . "\n");
    exit(1);
}
