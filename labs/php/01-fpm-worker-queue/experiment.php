<?php

declare(strict_types=1);

const ROOT = '/run/fpm-queue';
const FRONT = 'http://nginx:8080';
const POOLS = ['two' => [2, 9000], 'three' => [3, 9010]];
const SECOND = 1_000_000_000;
const OBSERVATION = 3 * SECOND;
const SAMPLE_INTERVAL = SECOND / 2;
const SLOW_IDS = ['slow-1', 'slow-2'];
const REQUEST_IDS = ['slow-1', 'slow-2', 'probe'];

function check(bool $condition, string $message): void
{
    if (!$condition) {
        throw new RuntimeException($message);
    }
}

function httpRequest(string $path): CurlHandle
{
    $request = curl_init(FRONT . $path);
    curl_setopt_array($request, [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_PROXY => '',
        CURLOPT_HTTP_VERSION => CURL_HTTP_VERSION_1_1,
        CURLOPT_FRESH_CONNECT => true,
        CURLOPT_FORBID_REUSE => true,
        CURLOPT_CONNECTTIMEOUT => 25,
        CURLOPT_TIMEOUT => 25,
    ]);
    return $request;
}

function get(string $path): string
{
    $request = httpRequest($path);
    $body = curl_exec($request);
    $http = curl_getinfo($request, CURLINFO_RESPONSE_CODE);
    check(is_string($body) && $http === 200, "$path HTTP=$http " . curl_error($request));
    return $body;
}

function listenerQueue(int $port): array
{
    $socket = sprintf('00000000:%04X', $port);
    $rows = file('/proc/net/tcp', FILE_IGNORE_NEW_LINES);
    foreach ($rows as $row) {
        $fields = preg_split('/\s+/', trim($row));
        // 0A = TCP_LISTEN。监听 socket 的 rx_queue 是等待 accept 的连接数。
        if ($fields[1] === $socket && $fields[3] === '0A') {
            [, $recv] = explode(':', $fields[4]);
            return [hexdec($recv), trim($row)];
        }
    }
    throw new RuntimeException("找不到 FPM 业务监听 /proc/net/tcp $socket");
}

function snapshot(string $pool, string $phase): array
{
    [$children, $port] = POOLS[$pool];
    $time = hrtime(true);
    $status = get("/$pool/status");
    [$recv, $row] = listenerQueue($port);
    printf("[%s %s ns=%d] status=/%s/status, /proc/net/tcp business=:%d recv_q=%d\n%s\n%s\n",
        $pool, $phase, $time, $pool, $port, $recv, rtrim($status), $row);

    preg_match_all('/^([\w ]+):\s*(.+)$/m', $status, $matches, PREG_SET_ORDER);
    $fields = array_column($matches, 2, 1);
    check(($fields['pool'] ?? '') === $pool && ($fields['process manager'] ?? '') === 'static', "$pool FPM 池或模式不符");
    foreach (['total processes', 'active processes', 'idle processes', 'listen queue', 'max listen queue'] as $key) {
        check(isset($fields[$key]) && ctype_digit($fields[$key]), "$pool 状态字段缺失或无效：$key");
    }
    check((int) $fields['total processes'] === $children, "$pool 实际 worker 数不符");
    return [
        'active' => (int) $fields['active processes'],
        'idle' => (int) $fields['idle processes'],
        'queue' => (int) $fields['listen queue'],
        'recv' => $recv,
    ];
}

function isIdle(string $pool, array $status): bool
{
    return $status === ['active' => 0, 'idle' => POOLS[$pool][0], 'queue' => 0, 'recv' => 0];
}

function waitForIdle(string $pool): void
{
    $deadline = hrtime(true) + 3 * SECOND;
    do {
        $status = snapshot($pool, 'idle-after');
        if (isIdle($pool, $status)) {
            return;
        }
        // HTTP 完成与 Linux 队列排空后，FPM 状态里的队列值仍可能滞后。
        usleep(250_000);
    } while (hrtime(true) < $deadline);
    assertIdle($pool, $status);
}

function assertIdle(string $pool, array $status): void
{
    check(isIdle($pool, $status), "$pool 业务池尚未排空");
}

function send(CurlMultiHandle $client, string $pool, string $id): void
{
    $request = httpRequest("/$pool/work?id=$id");
    curl_setopt($request, CURLOPT_PRIVATE, $id);
    check(curl_multi_add_handle($client, $request) === CURLM_OK, "无法加入请求 $id");
    printf("[%s send] id=%s ns=%d\n", $pool, $id, hrtime(true));
}

function pollRequests(CurlMultiHandle $client, array &$completed): void
{
    check(curl_multi_exec($client, $running) === CURLM_OK, 'HTTP 客户端无法推进并发请求');
    while ($result = curl_multi_info_read($client)) {
        $request = $result['handle'];
        $id = curl_getinfo($request, CURLINFO_PRIVATE);
        $http = curl_getinfo($request, CURLINFO_RESPONSE_CODE);
        $body = curl_multi_getcontent($request);
        $time = hrtime(true);
        printf("[http done] id=%s ns=%d status=%d curl=%d body=%s\n", $id, $time, $http, $result['result'], $body);
        check($result['result'] === CURLE_OK && $http === 200, "请求 $id 未成功完成");
        $completed[$id] = ['ns' => $time, 'body' => json_decode($body, true, flags: JSON_THROW_ON_ERROR)];
        curl_multi_remove_handle($client, $request);
    }
}

function readTrace(string $state): array
{
    $file = "$state/trace.jsonl";
    if (!is_file($file)) {
        return [];
    }
    $trace = fopen($file, 'r');
    check(flock($trace, LOCK_SH), '无法取得 PHP 请求轨迹读锁');
    $events = [];
    while (($line = fgets($trace)) !== false) {
        $event = json_decode($line, true, flags: JSON_THROW_ON_ERROR);
        check(!isset($events[$event['id']][$event['event']]), '发现重复的 PHP 请求标记');
        $events[$event['id']][$event['event']] = $event;
    }
    fclose($trace);
    return $events;
}

function runArm(string $pool): void
{
    $state = ROOT . "/$pool";
    assertIdle($pool, snapshot($pool, 'idle-before'));
    check(is_file("$state/gate") && !file_exists("$state/release") && !file_exists("$state/trace.jsonl"), "$pool 请先执行 seed 或 reset 再 seed");
    $gate = fopen("$state/gate", 'r+');
    check(flock($gate, LOCK_EX | LOCK_NB), "$pool 无法关闭放行闩锁");
    $client = curl_multi_init();
    $completed = [];
    try {
        foreach (SLOW_IDS as $id) {
            send($client, $pool, $id);
        }
        $deadline = hrtime(true) + 5 * SECOND;
        do {
            pollRequests($client, $completed);
            $events = readTrace($state);
            if (isset($events['slow-1']['entry'], $events['slow-2']['entry'])) {
                break;
            }
            usleep(20_000);
        } while (hrtime(true) < $deadline);
        check(isset($events['slow-1']['entry'], $events['slow-2']['entry']), "$pool 未观察到两条慢请求进入 PHP");
        $first = $events['slow-1']['entry'];
        $second = $events['slow-2']['entry'];
        check($first['pid'] !== $second['pid'] && $first['gate'] === 'closed' && $second['gate'] === 'closed'
            && !isset($events['slow-1']['exit']) && !isset($events['slow-2']['exit']) && $completed === [], "$pool 两条慢请求未同时持有不同 worker");
        $held = snapshot($pool, 'two-held');
        check($held === ['active' => 2, 'idle' => POOLS[$pool][0] - 2, 'queue' => 0, 'recv' => 0], "$pool 探针前的活跃数或队列不符");

        send($client, $pool, 'probe');
        $sent = hrtime(true);
        pollRequests($client, $completed);
        $deadline = $sent + OBSERVATION;
        $nextSample = $sent + SAMPLE_INTERVAL;
        $samples = [];
        while (hrtime(true) < $deadline) {
            pollRequests($client, $completed);
            if (hrtime(true) >= $nextSample) {
                $samples[] = snapshot($pool, 'probe-held');
                $nextSample += SAMPLE_INTERVAL;
            }
            usleep(10_000);
        }
        $beforeRelease = readTrace($state);
        $probeDoneBeforeRelease = isset($completed['probe']);
        check(!isset($beforeRelease['slow-1']['exit']) && !isset($beforeRelease['slow-2']['exit']), "$pool 放行前已有慢请求退出");
        $releaseStart = hrtime(true);
        // 先写标记，随后解锁。事件时间在同一容器内共享单调时钟。
        check(touch("$state/release"), "$pool 无法写入放行标记");
        $unlock = hrtime(true);
        check(flock($gate, LOCK_UN), "$pool 放行失败");
        printf("[%s release] probe_start_ns=%d mark_start_ns=%d unlock_start_ns=%d window_ms=%.3f probe_http_done=%s\n",
            $pool, $sent, $releaseStart, $unlock, ($releaseStart - $sent) / 1_000_000, $probeDoneBeforeRelease ? 'yes' : 'no');

        $deadline = hrtime(true) + 10 * SECOND;
        do {
            pollRequests($client, $completed);
            if (count($completed) === count(REQUEST_IDS)) {
                break;
            }
            usleep(20_000);
        } while (hrtime(true) < $deadline);
        check(count($completed) === count(REQUEST_IDS), "$pool 未在排空窗口收到所有响应");
        waitForIdle($pool);

        $events = readTrace($state);
        foreach (REQUEST_IDS as $id) {
            check(isset($events[$id]['entry'], $events[$id]['exit']), "$pool $id 缺少 PHP 入口或出口");
            $entry = $events[$id]['entry'];
            $exit = $events[$id]['exit'];
            check($entry['ns'] <= $exit['ns'] && $entry['pid'] === $exit['pid']
                && $completed[$id]['body'] === ['pool' => $pool, 'id' => $id, 'pid' => $entry['pid']], "$pool $id 轨迹与 HTTP 响应不符");
        }
        $workerExit = [];
        foreach (SLOW_IDS as $id) {
            $event = $events[$id]['exit'];
            check($event['ns'] >= $unlock && $event['gate'] === 'open', "$pool $id 未等到闩锁放行");
            $workerExit[$event['pid']] = $event['ns'];
        }
        $entry = $events['probe']['entry'];
        $exit = $events['probe']['exit'];
        check($entry['ns'] >= $sent, "$pool 探针早于本轮发起");
        check(count($samples) >= 3, "$pool 证据不足：占用期采样未覆盖 3 秒窗口");
        if ($pool === 'two') {
            check($entry['ns'] >= $unlock && $entry['gate'] === 'open' && $exit['gate'] === 'open', "$pool 反例：探针在两条慢请求仍占用时进入 PHP");
            check(isset($workerExit[$entry['pid']]) && $workerExit[$entry['pid']] <= $entry['ns'], "$pool 探针与已退出慢请求的 worker 未对齐");
            $queued = array_filter($samples, static fn(array $sample): bool =>
                $sample['active'] === 2 && $sample['idle'] === 0 && max($sample['queue'], $sample['recv']) > 0);
            check($queued !== [], "$pool 证据不足：FPM 与 Linux 均未观察到连接在业务监听队列等待");
        } else {
            $spare = array_filter($samples, static fn(array $sample): bool =>
                $sample === ['active' => 2, 'idle' => 1, 'queue' => 0, 'recv' => 0]);
            $waitingWithSpare = array_filter($samples, static fn(array $sample): bool =>
                $sample['active'] === 2 && $sample['idle'] === 1 && max($sample['queue'], $sample['recv']) > 0);
            if (!$probeDoneBeforeRelease && count($waitingWithSpare) >= 2) {
                throw new RuntimeException("$pool 反例：第三个 worker 空闲时探针持续在业务监听队列等待");
            }
            check($probeDoneBeforeRelease && $completed['probe']['ns'] < $releaseStart && $exit['ns'] < $releaseStart
                && $entry['gate'] === 'closed' && $exit['gate'] === 'closed' && !isset($workerExit[$entry['pid']]) && $spare !== [],
                "$pool 证据不足：未复核到探针使用第三个 worker 在放行前完成");
        }
        printf("[%s pass] samples=%d probe_pid=%d slow_pids=%s\n", $pool, count($samples), $entry['pid'], implode(',', array_keys($workerExit)));
    } finally {
        // 中途失败也释放慢请求，再输出已记录的原始轨迹。
        fclose($gate);
        curl_multi_close($client);
        $file = "$state/trace.jsonl";
        if (is_file($file)) {
            printf("[%s PHP trace.jsonl]\n%s", $pool, file_get_contents($file));
        }
    }
}

try {
    $command = $argv[1] ?? '';
    check(in_array($command, ['ready', 'seed', 'run', 'reset'], true), '未知实验命令');
    $operation = fopen(ROOT . '/driver.lock', 'c');
    check(flock($operation, LOCK_EX | LOCK_NB), '另一个实验命令仍在执行');
    foreach (array_keys(POOLS) as $pool) {
        $state = ROOT . "/$pool";
        switch ($command) {
            case 'ready':
                $body = get("/$pool/work?id=ready");
                $ready = json_decode($body, true, flags: JSON_THROW_ON_ERROR);
                check($ready['pool'] === $pool && $ready['id'] === 'ready' && $ready['php'] === PHP_VERSION, "$pool PHP 就绪响应不符");
                echo "$body\n";
                assertIdle($pool, snapshot($pool, 'ready'));
                break;
            case 'seed':
                check(!file_exists($state), "$pool 输入已存在，请先 reset");
                check(mkdir($state) && touch("$state/gate"), "$pool 初始化闩锁失败");
                printf("[%s seed] slow-1 slow-2 probe; fresh gate\n", $pool);
                break;
            case 'run':
                runArm($pool);
                break;
            case 'reset':
                assertIdle($pool, snapshot($pool, 'reset-idle'));
                foreach (['trace.jsonl', 'release', 'gate'] as $name) {
                    if (is_file("$state/$name")) {
                        check(unlink("$state/$name"), "$pool 无法清除 $name");
                    }
                }
                if (is_dir($state)) {
                    check(rmdir($state), "$pool 无法清除本轮状态目录");
                }
                printf("[%s reset] gate、release、trace.jsonl 已清除\n", $pool);
                break;
        }
    }
} catch (Throwable $error) {
    fwrite(STDERR, 'FAIL ' . $error->getMessage() . "\n");
    exit(1);
}
