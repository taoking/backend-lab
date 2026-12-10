<?php

declare(strict_types=1);

use Composer\InstalledVersions;
use Illuminate\Contracts\Console\Kernel;
use Illuminate\Support\Facades\Queue;
use Illuminate\Support\Facades\Redis;
use QueueLab\Ledger;
use QueueLab\PostLedgerJob;
use QueueLab\Trace;
use Symfony\Component\Process\Process;

require __DIR__.'/vendor/autoload.php';
$app = require __DIR__.'/bootstrap/app.php';
$app->make(Kernel::class)->bootstrap();

const MANIFEST = 'lab:php06:manifest';
const RETRY_AFTER = 3;
const HOLD_NS = 8_000_000_000;
const EMPTY_QUEUE = ['ready' => 0, 'reserved' => 0, 'delayed' => 0, 'notify' => 0];
const EMPTY_TABLES = ['ledger_count' => 0, 'claim_count' => 0];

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
    ];
}

function seed(): void
{
    $tables = Ledger::counts(Ledger::connect());
    check(Redis::dbsize() === 0 && $tables === EMPTY_TABLES, 'seed requires clean Redis and MySQL');
    output(['event' => 'seed_initial_state', 'redis_keys' => Redis::dbsize(), ...$tables]);

    $arms = [];
    foreach (['direct' => false, 'deduplicate' => true] as $arm => $deduplicate) {
        $queue = 'php06-'.bin2hex(random_bytes(6));
        $businessId = 'php06-'.$arm;
        $id = Queue::connection('redis')->push(new PostLedgerJob($queue, $businessId, $deduplicate), '', $queue);
        $payload = json_decode(Redis::lindex("queues:$queue", 0), true, flags: JSON_THROW_ON_ERROR);
        $state = queueState($queue);
        check($payload['id'] === $id && $payload['attempts'] === 0
            && $state === ['ready' => 1, 'reserved' => 0, 'delayed' => 0, 'notify' => 1], 'expected one fresh job per arm');
        $manifest = [
            'arm' => $arm, 'queue' => $queue, 'business_id' => $businessId, 'uuid' => $payload['uuid'],
        ];
        output(Trace::record($queue, 'seeded', $manifest + [
            'job_id' => $id, 'payload_attempts' => $payload['attempts'], 'state' => $state,
        ]));
        $arms[] = $manifest;
    }
    Redis::set(MANIFEST, json_encode($arms, JSON_THROW_ON_ERROR));
}

function startWorker(string $queue, string $role): Process
{
    $worker = new Process([
        PHP_BINARY, __DIR__.'/artisan', 'queue:work', 'redis', "--queue=$queue",
        '--timeout=15', '--tries=2', '--sleep=1', '--no-interaction', '--no-ansi',
    ], env: ['LAB_ROLE' => $role]);
    $worker->start();
    Trace::record($queue, 'worker_spawn', [
        'worker_role' => $role, 'worker_pid' => $worker->getPid(), 'command' => $worker->getCommandLine(),
    ]);

    return $worker;
}

function eventsOf(array $events, string $name, ?string $role = null): array
{
    return array_values(array_filter($events, static fn (array $row): bool =>
        $row['event'] === $name && ($role === null || $row['role'] === $role)
    ));
}

function waitFor(string $queue, array $workers, string $event): array
{
    $deadline = hrtime(true) + 5_000_000_000;
    do {
        foreach ($workers as $role => $worker) {
            check($worker->isRunning(), "worker $role exited while waiting for A $event");
        }
        $found = eventsOf(Trace::read($queue), $event, 'A');
        if ($found !== []) {
            return $found[0];
        }
        usleep(20_000);
    } while (hrtime(true) < $deadline);

    throw new RuntimeException("deadline exceeded while waiting for A $event");
}

function runArm(array $arm): void
{
    ['queue' => $queue, 'business_id' => $businessId] = $arm;
    output(['event' => 'arm_start', ...$arm, 'state' => queueState($queue)]);
    $workers = [];
    $workerErrors = [];
    try {
        $workers['A'] = startWorker($queue, 'A');
        $started = waitFor($queue, $workers, 'job_start');
        $releaseAt = $started['mono_ns'] + HOLD_NS;
        $workers['B'] = startWorker($queue, 'B');

        // 放行时间只取决于 A 进入 handle 的时刻。
        while (($remaining = $releaseAt - hrtime(true)) > 0) {
            time_nanosleep(intdiv($remaining, 1_000_000_000), $remaining % 1_000_000_000);
        }
        Trace::release($queue, $releaseAt);
        waitFor($queue, $workers, 'job_processed');
    } finally {
        foreach ($workers as $role => $worker) {
            $exit = $worker->stop(3);
            Trace::record($queue, 'worker_exit', ['worker_role' => $role, 'code' => $exit]);
            $workerErrors[$role] = trim($worker->getErrorOutput());
            foreach (['stdout' => $worker->getOutput(), 'stderr' => $worker->getErrorOutput()] as $stream => $data) {
                if (trim($data) !== '') {
                    output(['event' => 'worker_output', 'queue' => $queue, 'worker_role' => $role, 'stream' => $stream, 'data' => $data]);
                }
            }
        }
        $events = Trace::read($queue);
        foreach ($events as $index => $row) {
            output(['seq' => $index + 1, ...$row]);
        }
        $state = queueState($queue);
        $observer = Ledger::connect();
        $observerId = Ledger::connectionId($observer);
        $snapshot = Ledger::snapshot($observer, $businessId);
        output(['event' => 'arm_final', ...$arm, 'state' => $state, 'observer_connection_id' => $observerId, ...$snapshot]);
    }
    check($workerErrors === ['A' => '', 'B' => ''] && $state === EMPTY_QUEUE, 'worker error or unfinished Redis queue state');
    verifyQueue($arm['uuid'], $events);
    verifyLedger($arm, $events, $observerId, $snapshot);
}

function verifyQueue(string $uuid, array $events): void
{
    foreach (['JobFailed', 'JobExceptionOccurred', 'JobTimedOut'] as $failure) {
        check(eventsOf($events, $failure) === [], "worker reported $failure");
    }
    $workers = eventsOf($events, 'worker_start');
    $spawns = eventsOf($events, 'worker_spawn');
    check(array_column($workers, 'role') === ['A', 'B']
        && count(array_unique(array_column($workers, 'pid'))) === 2
        && array_column($workers, 'pid') === array_column($spawns, 'worker_pid')
        && array_column(eventsOf($events, 'worker_exit'), 'code') === [0, 0], 'expected two clean Artisan workers');
    foreach ($workers as $worker) {
        check($worker['retry_after'] === RETRY_AFTER && $worker['block_for'] === null
            && $worker['connection'] === 'redis' && $worker['driver'] === 'redis' && $worker['redis_client'] === 'predis'
            && (int) $worker['timeout'] === 15 && (int) $worker['tries'] === 2 && (int) $worker['sleep'] === 1,
            'unexpected Laravel worker configuration');
    }

    foreach (['job_processing', 'job_start', 'job_end', 'job_processed', 'transaction_begin'] as $event) {
        $rows = eventsOf($events, $event);
        usort($rows, static fn (array $a, array $b): int => $a['attempt'] <=> $b['attempt']);
        check(array_column($rows, 'role') === ['A', 'B']
            && array_column($rows, 'attempt') === [1, 2] && array_column($rows, 'uuid') === [$uuid, $uuid]
            && array_column($rows, 'pid') === array_column($workers, 'pid'), "unexpected attempts or identity at $event");
    }

    [$aClaim, $bClaim] = eventsOf($events, 'job_processing');
    foreach ([$aClaim, $bClaim] as $claim) {
        $polls = array_filter(eventsOf($events, 'poll_start', $claim['role']),
            static fn (array $row): bool => $row['poll'] === $claim['poll']);
        $poll = array_values($polls)[0];
        $score = $claim['reserved'][0]['score'] ?? 0;
        $base = $score - RETRY_AFTER;
        check($claim['reserved'] === [['uuid' => $uuid, 'attempt' => $claim['attempt'], 'score' => $score]]
            && $claim['job_timeout'] === null
            && $base >= intdiv($poll['epoch_us'], 1_000_000)
            && $base <= intdiv($claim['epoch_us'], 1_000_000), 'reservation UUID, attempt or score mismatch');
    }

    $expiry = $aClaim['reserved'][0]['score'] * 1_000_000;
    $preExpiry = array_filter(eventsOf($events, 'poll_empty', 'B'),
        static fn (array $row): bool => $row['epoch_us'] < $expiry);
    [$bProcessed, $aProcessed] = eventsOf($events, 'job_processed');
    $aStart = eventsOf($events, 'job_start', 'A')[0];
    $aReleased = eventsOf($events, 'release_seen', 'A')[0];
    $release = eventsOf($events, 'release_signal')[0];
    check($preExpiry !== [] && $bClaim['epoch_us'] >= $expiry && $bProcessed['role'] === 'B'
        && $workers[1]['mono_ns'] > $aStart['mono_ns'] && $bProcessed['mono_ns'] < $release['mono_ns']
        && $release['mono_ns'] < $aReleased['mono_ns'] && $aReleased['mono_ns'] < $aProcessed['mono_ns']
        && $aProcessed['role'] === 'A' && $aProcessed['reserved_count'] === 0 && $bProcessed['reserved_count'] === 0,
        'workers did not overlap, with B finishing after expiry and before A release');
    check($release['target_mono_ns'] === $aStart['mono_ns'] + HOLD_NS
        && $release['mono_ns'] >= $release['target_mono_ns']
        && $release['mono_ns'] <= $release['target_mono_ns'] + 250_000_000, 'release missed the scheduled window');
}

function verifyLedger(array $arm, array $events, int $observerId, array $snapshot): void
{
    $deduplicate = $arm['arm'] === 'deduplicate';
    $begins = eventsOf($events, 'transaction_begin');
    $commits = eventsOf($events, 'transaction_commit');
    $inserts = eventsOf($events, 'claim_inserted');
    $duplicates = eventsOf($events, 'claim_duplicate');
    $rollbacks = eventsOf($events, 'transaction_rollback');
    $results = eventsOf($events, 'job_end');
    $connections = array_column($begins, 'mysql_connection_id');

    check(array_column($begins, 'business_id') === [$arm['business_id'], $arm['business_id']]
        && array_column($begins, 'role') === ['B', 'A'] && count(array_unique([...$connections, $observerId])) === 3,
        'expected the same business ID and independent MySQL connections');
    check($begins[0]['mono_ns'] < $commits[0]['mono_ns'] && $commits[0]['mono_ns'] < $results[0]['mono_ns']
        && $begins[1]['mono_ns'] > eventsOf($events, 'release_seen', 'A')[0]['mono_ns'],
        'unexpected MySQL timing');
    if ($deduplicate) {
        check(array_column($inserts, 'mysql_connection_id') === [$connections[0]]
            && $inserts[0]['mono_ns'] < $commits[0]['mono_ns']
            && array_column($commits, 'mysql_connection_id') === [$connections[0]]
            && array_column($duplicates, 'mysql_connection_id') === [$connections[1]]
            && $duplicates[0]['sqlstate'] === '23000' && $duplicates[0]['mysql_error'] === 1062
            && array_column($rollbacks, 'mysql_connection_id') === [$connections[1]]
            && $begins[1]['mono_ns'] < $duplicates[0]['mono_ns']
            && $duplicates[0]['mono_ns'] < $rollbacks[0]['mono_ns'] && $rollbacks[0]['mono_ns'] < $results[1]['mono_ns'],
            'expected one successful claim and one specific duplicate-key rollback');
    } else {
        check($inserts === [] && $duplicates === [] && $rollbacks === []
            && array_column($commits, 'mysql_connection_id') === $connections
            && $begins[1]['mono_ns'] < $commits[1]['mono_ns'] && $commits[1]['mono_ns'] < $results[1]['mono_ns'],
            'expected two direct commits');
    }

    $writes = $deduplicate ? 1 : 2;
    check(array_column($results, 'outcome') === ($deduplicate ? ['posted', 'duplicate'] : ['posted', 'posted'])
        && $snapshot['claim_rows'] === ($deduplicate ? [$arm['business_id']] : [])
        && array_column($snapshot['ledger_rows'], 'amount_cents') === array_fill(0, $writes, Ledger::AMOUNT_CENTS)
        && $snapshot['total_cents'] === $writes * Ledger::AMOUNT_CENTS, 'independent MySQL reconciliation failed');
    output(['event' => 'arm_verified', 'arm' => $arm['arm'], 'attempts' => 2, 'ledger_rows' => $writes, 'total_cents' => $snapshot['total_cents']]);
}

function rollbackProbe(): void
{
    $businessId = 'php06-rollback';
    $writer = Ledger::connect();
    $observer = Ledger::connect();
    $writerId = Ledger::connectionId($writer);
    $observerId = Ledger::connectionId($observer);
    check($writerId !== $observerId, 'rollback probe requires independent connections');

    $sample = static function (string $stage, PDO $db, int $ledger, int $claims) use ($businessId): void {
        $snapshot = Ledger::snapshot($db, $businessId);
        output(['event' => 'rollback_probe', 'stage' => $stage, 'mysql_connection_id' => Ledger::connectionId($db), ...$snapshot]);
        check(count($snapshot['ledger_rows']) === $ledger && count($snapshot['claim_rows']) === $claims
            && $snapshot['total_cents'] === $ledger * Ledger::AMOUNT_CENTS, "unexpected probe result at $stage");
    };

    $sample('before', $observer, 0, 0);
    $writer->beginTransaction();
    Ledger::claim($writer, $businessId);
    Ledger::write($writer, $businessId);
    $sample('writer_uncommitted', $writer, 1, 1);
    $sample('observer_before_rollback', $observer, 0, 0);
    $writer->rollBack();
    $sample('observer_after_rollback', $observer, 0, 0);

    $writer->beginTransaction();
    Ledger::claim($writer, $businessId);
    Ledger::write($writer, $businessId);
    $writer->commit();
    $sample('observer_after_retry_commit', $observer, 1, 1);
}

function resetExperiment(): void
{
    $db = Ledger::connect();
    $keys = Redis::dbsize();
    $tables = Ledger::counts($db);
    $db->beginTransaction();
    $db->exec('DELETE FROM ledger');
    $db->exec('DELETE FROM operation_claims');
    $db->commit();
    // 此 Redis DB 0 为本题独享。DELETE 保留 MySQL 实例、表及自增序列。
    Redis::flushdb();
    $after = Ledger::counts($db);
    output([
        'event' => 'reset', 'mysql_server_uuid' => $db->query('SELECT @@server_uuid')->fetchColumn(),
        'before' => ['redis_keys' => $keys, ...$tables], 'after' => ['redis_keys' => Redis::dbsize(), ...$after],
    ]);
    check($after === EMPTY_TABLES && Redis::dbsize() === 0, 'reset did not clear experiment state');
}

try {
    $command = $argv[1] ?? '';
    if (in_array($command, ['seed', 'run', 'reset'], true)) {
        $lock = fopen('/tmp/php06.lock', 'c');
        check($lock !== false && flock($lock, LOCK_EX | LOCK_NB), 'another lab command is running');
    }

    switch ($command) {
        case 'ready':
            $pong = (string) Redis::ping();
            check($pong === 'PONG', 'Predis PING did not return PONG');
            $db = Ledger::connect();
            $info = $db->query(
                'SELECT @@version AS mysql, @@server_uuid AS mysql_server_uuid, CURRENT_USER() AS mysql_user, @@transaction_isolation AS isolation'
            )->fetch(PDO::FETCH_ASSOC);
            output([
                'event' => 'ready', 'redis_ping' => $pong, 'architecture' => php_uname('m'),
                'php_sapi' => PHP_SAPI, 'php' => PHP_VERSION, 'pcntl' => extension_loaded('pcntl'),
                'pdo_mysql' => extension_loaded('pdo_mysql'), 'laravel' => $app->version(),
                'predis' => InstalledVersions::getPrettyVersion('predis/predis'), ...$info, ...Ledger::counts($db),
            ]);
            break;
        case 'seed':
            seed();
            break;
        case 'run':
            $raw = Redis::get(MANIFEST);
            check($raw !== null && Ledger::counts(Ledger::connect()) === EMPTY_TABLES, 'run requires seed and empty tables');
            $arms = json_decode($raw, true, flags: JSON_THROW_ON_ERROR);
            foreach ($arms as $arm) {
                check(queueState($arm['queue'])['ready'] === 1
                    && count(Trace::read($arm['queue'])) === 1, 'run requires freshly seeded arms');
            }
            foreach ($arms as $arm) {
                runArm($arm);
            }
            rollbackProbe();
            break;
        case 'reset':
            resetExperiment();
            break;
        default:
            throw new RuntimeException('expect ready, seed, run or reset');
    }
} catch (Throwable $exception) {
    fwrite(STDERR, $exception::class.': '.$exception->getMessage().PHP_EOL);
    exit(1);
}
