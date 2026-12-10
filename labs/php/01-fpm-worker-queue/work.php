<?php

declare(strict_types=1);

header('Content-Type: application/json');
$pool = $_SERVER['LAB_POOL'] ?? '';
$id = $_GET['id'] ?? '';
if (!in_array($pool, ['two', 'three'], true) || !in_array($id, ['ready', 'slow-1', 'slow-2', 'probe'], true)) {
    http_response_code(400);
    exit;
}

$pid = getmypid();
if ($id === 'ready') {
    echo json_encode(['pool' => $pool, 'id' => $id, 'pid' => $pid, 'php' => PHP_VERSION], JSON_THROW_ON_ERROR);
    exit;
}

$state = "/run/fpm-queue/$pool";
$gate = fopen("$state/gate", 'r');
if ($gate === false) {
    http_response_code(409);
    exit;
}

$record = static function (string $event) use ($state, $id, $pid): void {
    $time = hrtime(true);
    clearstatcache(true, "$state/release");
    $line = json_encode([
        'id' => $id, 'pid' => $pid, 'event' => $event, 'ns' => $time,
        'gate' => is_file("$state/release") ? 'open' : 'closed',
    ], JSON_THROW_ON_ERROR) . "\n";
    if (file_put_contents("$state/trace.jsonl", $line, FILE_APPEND | LOCK_EX) !== strlen($line)) {
        throw new RuntimeException('写入 PHP 请求轨迹失败');
    }
};

$record('entry');
if ($id !== 'probe' && !flock($gate, LOCK_SH)) {
    throw new RuntimeException('等待放行闩锁失败');
}
$record('exit');
fclose($gate);
echo json_encode(['pool' => $pool, 'id' => $id, 'pid' => $pid], JSON_THROW_ON_ERROR);
