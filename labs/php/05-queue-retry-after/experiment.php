<?php

declare(strict_types=1);

use Composer\InstalledVersions;
use Illuminate\Contracts\Console\Kernel;
use Illuminate\Support\Facades\Queue;
use Illuminate\Support\Facades\Redis;
use QueueLab\IncrementJob;
use QueueLab\Trace;
use Symfony\Component\Process\Process;

require __DIR__.'/vendor/autoload.php';
$app = require __DIR__.'/bootstrap/app.php';
$app->make(Kernel::class)->bootstrap();

const MANIFEST = 'lab:php05:manifest';
const HOLD_NS = 8_000_000_000;

function output(array $record): void
{
    echo json_encode($record, JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR), PHP_EOL;
}

function check(bool $condition, string $message): void
{
    if (! $condition) {
        throw new RuntimeException($message);
    }
}

function queueState(string $queue): array
{
    return [
        'ready' => Redis::llen("queues:$queue"),
        'reserved' => Redis::zcard("queues:$queue:reserved"),
        'delayed' => Redis::zcard("queues:$queue:delayed"),
        'notify' => Redis::llen("queues:$queue:notify"),
        'writes' => (int) Redis::get("lab:$queue:writes"),
    ];
}

function seed(): void
{
    check(Redis::dbsize() === 0, 'seed requires a fresh Redis instance or reset');
    $arms = [];
    foreach ([3, 20] as $retryAfter) {
        $queue = 'php05-'.bin2hex(random_bytes(6));
        $id = Queue::connection('redis')->push(new IncrementJob($queue), '', $queue);
        $payload = json_decode(Redis::lindex("queues:$queue", 0), true, flags: JSON_THROW_ON_ERROR);
        $arm = ['queue' => $queue, 'retry_after' => $retryAfter, 'uuid' => $payload['uuid']];
        $state = queueState($queue);
        check($payload['id'] === $id && $payload['attempts'] === 0 && $state === [
            'ready' => 1, 'reserved' => 0, 'delayed' => 0, 'notify' => 1, 'writes' => 0,
        ], 'seed must create precisely one previously unattempted task');
        output(Trace::record($queue, 'seeded', [
            'retry_after' => $retryAfter,
            'uuid' => $payload['uuid'],
            'job_id' => $id,
            'payload_attempts' => $payload['attempts'],
            'state' => $state,
        ]));
        $arms[] = $arm;
    }
    Redis::set(MANIFEST, json_encode($arms, JSON_THROW_ON_ERROR));
}

function worker(string $queue, int $retryAfter, string $role): Process
{
    $worker = new Process([
        PHP_BINARY, __DIR__.'/artisan', 'queue:work', 'redis', "--queue=$queue",
        '--timeout=15', '--tries=2', '--sleep=1', '--no-interaction', '--no-ansi',
    ], env: ['LAB_QUEUE' => $queue, 'LAB_RETRY_AFTER' => (string) $retryAfter, 'LAB_ROLE' => $role]);
    $worker->start();
    Trace::record($queue, 'worker_spawn', [
        'worker_role' => $role, 'worker_pid' => $worker->getPid(), 'command' => $worker->getCommandLine(),
    ]);
    return $worker;
}

function eventsOf(array $rows, string $name, ?string $role = null): array
{
    return array_values(array_filter($rows, static fn (array $row): bool =>
        $row['event'] === $name && ($role === null || $row['role'] === $role)
    ));
}

function waitFor(string $queue, array $workers, callable $condition, float $seconds, string $description): mixed
{
    $deadline = hrtime(true) + (int) ($seconds * 1_000_000_000);
    do {
        foreach ($workers as $role => $worker) {
            check($worker->isRunning(), "worker $role exited while waiting for $description");
        }
        if ($found = $condition(Trace::read($queue))) {
            return $found;
        }
        usleep(20_000);
    } while (hrtime(true) < $deadline);

    throw new RuntimeException("deadline exceeded while waiting for $description");
}

function pollStart(array $events, array $completion): array
{
    foreach (eventsOf($events, 'poll_start', $completion['role']) as $start) {
        if ($start['poll'] === $completion['poll'] && $start['pid'] === $completion['pid']) {
            return $start;
        }
    }

    throw new RuntimeException('poll completion has no matching JobPopping event');
}

function postExpiryEmpty(array $events, int $expiry): array
{
    return array_values(array_filter(
        eventsOf($events, 'poll_empty', 'B'),
        static fn (array $idle): bool => pollStart($events, $idle)['epoch_us'] >= $expiry * 1_000_000,
    ));
}

function firstScore(array $events): int
{
    $members = eventsOf($events, 'job_processing', 'A')[0]['reserved'] ?? [];
    check(count($members) === 1, 'A must observe exactly one reserved member at first claim');
    return $members[0]['score'];
}

function runArm(array $arm): void
{
    ['queue' => $queue, 'retry_after' => $retryAfter, 'uuid' => $uuid] = $arm;
    output(['event' => 'arm_start', ...$arm, 'state' => queueState($queue)]);
    $workers = [];
    $workerErrors = [];
    try {
        $workers['A'] = worker($queue, $retryAfter, 'A');
        $started = waitFor(
            $queue, $workers, static fn (array $events) => eventsOf($events, 'job_start', 'A')[0] ?? null,
            5, 'A entering handle',
        );
        $deadline = $started['mono_ns'] + HOLD_NS;
        $workers['B'] = worker($queue, $retryAfter, 'B');

        // 唯一放行条件是 A 开始执行的单调时钟。这里从不检查 B 的结果。
        while (($remaining = $deadline - hrtime(true)) > 0) {
            time_nanosleep(intdiv($remaining, 1_000_000_000), $remaining % 1_000_000_000);
        }
        Trace::release($queue, $deadline);

        waitFor(
            $queue, $workers, static fn (array $events) => eventsOf($events, 'job_processed', 'A'),
            4, 'A JobProcessed',
        );
        if ($retryAfter === 20) {
            $expiry = firstScore(Trace::read($queue));
            waitFor(
                $queue, $workers, static fn (array $events) => postExpiryEmpty($events, $expiry),
                16, 'B completing an empty poll after the original expiry',
            );
        }
    } finally {
        foreach ($workers as $role => $worker) {
            $exit = $worker->stop(3);
            Trace::record($queue, 'worker_exit', ['worker_role' => $role, 'code' => $exit]);
            $workerErrors[$role] = trim($worker->getErrorOutput());
            foreach (['stdout' => $worker->getOutput(), 'stderr' => $worker->getErrorOutput()] as $stream => $data) {
                output(['event' => 'worker_output', 'queue' => $queue, 'worker_role' => $role, 'stream' => $stream, 'data' => $data]);
            }
        }
        $events = Trace::read($queue);
        foreach ($events as $index => $row) {
            output(['seq' => $index + 1, ...$row]);
        }
        $state = queueState($queue);
        output(['event' => 'arm_final', ...$arm, 'state' => $state]);
    }
    check($workerErrors === ['A' => '', 'B' => ''], 'unexpected Artisan worker stderr');
    verify($arm, $events, $state);
}

function verify(array $arm, array $events, array $final): void
{
    ['queue' => $queue, 'retry_after' => $retryAfter, 'uuid' => $uuid] = $arm;
    $expiry = firstScore($events);
    $release = eventsOf($events, 'release_signal')[0];
    $releaseDelay = $release['mono_ns'] - $release['target_mono_ns'];
    check($releaseDelay >= 0 && $releaseDelay <= 250_000_000, 'release outside the scheduling window');

    $starts = eventsOf($events, 'worker_start');
    $spawns = eventsOf($events, 'worker_spawn');
    $exits = eventsOf($events, 'worker_exit');
    check(array_column($starts, 'role') === ['A', 'B'] && count($spawns) === 2 && count($exits) === 2
        && $starts[0]['pid'] !== $starts[1]['pid'], 'expected two distinct Artisan workers');
    foreach ($starts as $index => $worker) {
        check($worker['pid'] === $spawns[$index]['worker_pid']
            && $worker['role'] === $spawns[$index]['worker_role']
            && $worker['retry_after'] === $retryAfter && $worker['block_for'] === null
            && $worker['connection'] === 'redis' && $worker['driver'] === 'redis' && $worker['redis_client'] === 'predis'
            && (int) $worker['timeout'] === 15 && (int) $worker['tries'] === 2 && (int) $worker['sleep'] === 1
            && $exits[$index]['code'] === 0, 'unexpected worker configuration or exit');
    }
    foreach (['JobFailed', 'JobExceptionOccurred', 'JobTimedOut'] as $failure) {
        check(eventsOf($events, $failure) === [], "worker reported $failure");
    }
    $aStart = eventsOf($events, 'job_start', 'A')[0];
    check($starts[1]['mono_ns'] > $aStart['mono_ns'], 'B started before A entered handle');
    $preExpiry = array_filter(
        eventsOf($events, 'poll_empty', 'B'),
        static fn (array $idle): bool => $idle['epoch_us'] < $expiry * 1_000_000
            && $idle['mono_ns'] < $release['mono_ns'],
    );
    check($preExpiry !== [], 'B did not complete an empty poll while A was active before expiry');

    $processing = eventsOf($events, 'job_processing');
    $processed = eventsOf($events, 'job_processed');
    $writes = eventsOf($events, 'business_write');
    $short = $retryAfter === 3;
    $roles = $short ? ['A', 'B'] : ['A'];
    foreach ([$processing, eventsOf($events, 'job_start'), $writes, eventsOf($events, 'job_end'), $processed] as $stage) {
        usort($stage, static fn (array $a, array $b): int => $a['attempt'] <=> $b['attempt']);
        check(array_column($stage, 'role') === $roles
            && array_column($stage, 'attempt') === range(1, count($roles))
            && array_column($stage, 'uuid') === array_fill(0, count($roles), $uuid), 'unexpected execution identity or count');
    }
    foreach ($processing as $claim) {
        $member = $claim['reserved'][0] ?? [];
        $base = ($member['score'] ?? 0) - $retryAfter;
        $start = pollStart($events, $claim);
        check(count($claim['reserved']) === 1 && $claim['job_timeout'] === null
            && $member['uuid'] === $uuid && $member['attempt'] === $claim['attempt']
            && $base >= intdiv($start['epoch_us'], 1_000_000)
            && $base <= intdiv($claim['epoch_us'], 1_000_000), 'reservation membership or score mismatch');
    }
    check(array_column($processed, 'reserved_count') === array_fill(0, count($roles), 0),
        'the arm still had a reserved member at JobProcessed');
    $aProcessed = eventsOf($events, 'job_processed', 'A')[0];
    $aReleased = eventsOf($events, 'release_seen', 'A')[0];
    $aWrite = eventsOf($events, 'business_write', 'A')[0];
    check($release['mono_ns'] < $aReleased['mono_ns'] && $aReleased['mono_ns'] < $aWrite['mono_ns']
        && $aWrite['mono_ns'] < $aProcessed['mono_ns'], 'A did not write and finish after release');
    if ($short) {
        check($processing[1]['epoch_us'] >= $expiry * 1_000_000
            && eventsOf($events, 'job_processed', 'B')[0]['mono_ns'] < $release['mono_ns'],
            'B did not claim after expiry and finish before A release');
        check(array_column($writes, 'result') === [1, 2], 'expected B then A writing the same counter');
    } else {
        check($aProcessed['epoch_us'] < $expiry * 1_000_000 && postExpiryEmpty($events, $expiry) !== [],
            'A did not finish before expiry or B had no post-expiry empty poll');
        check(array_column($writes, 'result') === [1], 'expected only A writing the counter');
    }
    check($final === [
        'ready' => 0, 'reserved' => 0, 'delayed' => 0, 'notify' => 0, 'writes' => count($roles),
    ], 'unexpected final Redis state');
    output(['event' => 'arm_verified', 'queue' => $queue, 'retry_after' => $retryAfter, 'writes' => $final['writes']]);
}

try {
    $command = $argv[1] ?? '';
    if (in_array($command, ['seed', 'run', 'reset'], true)) {
        // run 独占实验状态，避免同时 reset 或重复开始同一批。
        $lock = fopen('/tmp/php05.lock', 'c');
        check($lock !== false && flock($lock, LOCK_EX | LOCK_NB), 'another lab command is running');
    }
    switch ($command) {
        case 'ready':
            $pong = (string) Redis::ping();
            check($pong === 'PONG', 'Predis PING did not return PONG');
            output([
                'event' => 'ready', 'redis_ping' => $pong, 'architecture' => php_uname('m'),
                'php_sapi' => PHP_SAPI, 'php' => PHP_VERSION, 'pcntl' => extension_loaded('pcntl'),
                'laravel' => $app->version(), 'predis' => InstalledVersions::getPrettyVersion('predis/predis'),
            ]);
            break;
        case 'seed':
            seed();
            break;
        case 'run':
            $raw = Redis::get(MANIFEST);
            check($raw !== null, 'run requires seed');
            $arms = json_decode($raw, true, flags: JSON_THROW_ON_ERROR);
            foreach ($arms as $arm) {
                check(queueState($arm['queue'])['ready'] === 1
                    && count(Trace::read($arm['queue'])) === 1, 'run requires newly seeded arms');
            }
            foreach ($arms as $arm) {
                runArm($arm);
            }
            break;
        case 'reset':
            // DB 0 belongs to this one ephemeral Redis service.
            $before = Redis::dbsize();
            Redis::flushdb();
            output(['event' => 'reset', 'keys_before' => $before, 'keys_after' => Redis::dbsize()]);
            break;
        default:
            throw new RuntimeException('expect ready, seed, run or reset');
    }
} catch (Throwable $exception) {
    fwrite(STDERR, $exception::class.': '.$exception->getMessage().PHP_EOL);
    exit(1);
}
