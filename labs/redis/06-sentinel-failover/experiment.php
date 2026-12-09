<?php

declare(strict_types=1);

require __DIR__ . '/resp.php';

const SENTINELS = ['sentinel1', 'sentinel2', 'sentinel3'];
const SEED = 'lab:seed';
const TARGET = 'lab:target';
const POST = 'lab:post';

function emit(string $event, array $fields = []): void
{
    echo json_encode([
        'event' => $event,
        'unix_s' => microtime(true),
        'mono_ns' => hrtime(true),
    ] + $fields, JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR), "\n";
}

function check(bool $condition, string $message): void
{
    if (!$condition) {
        throw new RuntimeException($message);
    }
}

function until(string $label, float $seconds, callable $probe): mixed
{
    $deadline = hrtime(true) + (int) ($seconds * 1e9);
    $lastError = '';
    do {
        try {
            $value = $probe();
            if ($value !== null) {
                return $value;
            }
        } catch (TransportError | RedisReplyError $error) {
            $lastError = ': ' . $error->getMessage();
        }
        usleep(25000);
    } while (hrtime(true) < $deadline);
    throw new RuntimeException("$label timed out$lastError");
}

function publish(string $path, array $record): void
{
    $temp = $path . '.tmp';
    $json = json_encode($record, JSON_THROW_ON_ERROR);
    check(file_put_contents($temp, $json . "\n") !== false, "write $temp failed");
    check(rename($temp, $path), "publish $path failed");
}

function loadRecord(string $path): array
{
    return json_decode(file_get_contents($path), true, 512, JSON_THROW_ON_ERROR);
}

function trace(string $at, Resp $redis, array $command, ?int $clientId = null): mixed
{
    $context = ['at' => $at, 'address' => $redis->address, 'client_id' => $clientId, 'command' => $command];
    emit('send', $context);
    try {
        $reply = $redis->command(...$command);
    } catch (TransportError | RedisReplyError $error) {
        emit('command_error', $context + [
            'error_type' => $error::class, 'error' => $error->getMessage(), 'resp' => $redis->wire,
        ]);
        throw $error;
    }
    emit('reply', $context + [
        'reply_type' => get_debug_type($reply),
        'reply' => $reply,
    ] + (in_array($command[0], ['CLIENT', 'SET', 'WAIT', 'GET'], true) ? ['resp' => $redis->wire] : []));
    return $reply;
}

function infoFields(string $reply): array
{
    $fields = [];
    foreach (explode("\r\n", $reply) as $line) {
        $parts = explode(':', $line, 2);
        if (count($parts) === 2) {
            [$key, $value] = $parts;
            $fields[$key] = $value;
        }
    }
    return $fields;
}

function sentinelFields(array $reply): array
{
    $fields = [];
    for ($i = 0; $i < count($reply); $i += 2) {
        $fields[$reply[$i]] = $reply[$i + 1];
    }
    return $fields;
}

function sentinelTopology(Resp $sentinel): array
{
    $master = sentinelFields($sentinel->command('SENTINEL', 'MASTER', 'lab'));
    $peers = array_map('sentinelFields', $sentinel->command('SENTINEL', 'SENTINELS', 'lab'));
    $replicas = array_map('sentinelFields', $sentinel->command('SENTINEL', 'REPLICAS', 'lab'));

    return [
        'master' => array_intersect_key($master, array_flip([
            'ip', 'port', 'runid', 'flags', 'config-epoch', 'quorum', 'down-after-milliseconds',
            'failover-timeout', 'num-slaves', 'num-other-sentinels',
        ])),
        'peers' => array_column($peers, 'runid'),
        'replicas' => array_map(
            static fn (array $replica): array => array_intersect_key($replica, array_flip(['ip', 'port', 'runid', 'flags'])),
            $replicas,
        ),
        'ckquorum' => $sentinel->command('SENTINEL', 'CKQUORUM', 'lab'),
        'myid' => $sentinel->command('SENTINEL', 'MYID'),
    ];
}

function pingAll(): void
{
    $pongs = until('PHP RESP PING on data and Sentinel nodes', 15, static function (): ?array {
        $pongs = [];
        foreach (['primary' => 6379, 'replica' => 6379] + array_fill_keys(SENTINELS, 26379) as $host => $port) {
            $redis = new Resp($host, $port);
            $pongs[$redis->address] = $redis->command('PING');
        }
        return array_unique($pongs) === ['primary:6379' => 'PONG'] ? $pongs : null;
    });
    emit('ready', ['php_version' => PHP_VERSION, 'pings' => $pongs]);
}

function seed(): void
{
    $primary = new Resp('primary');
    $replica = new Resp('replica');
    $info = [];
    foreach (['primary' => $primary, 'replica' => $replica] as $node => $redis) {
        $info[$node] = array_intersect_key(
            infoFields($redis->command('INFO', 'server')),
            array_flip(['redis_version', 'redis_mode', 'process_id', 'run_id']),
        );
        emit('data_identity', ['node' => $node, 'address' => $redis->address] + $info[$node]);
    }

    $roles = until('primary and connected replica', 15, static function () use ($primary, $replica): ?array {
        $roles = [$primary->command('ROLE'), $replica->command('ROLE')];
        return $roles[0][0] === 'master' && count($roles[0][2]) === 1
            && $roles[1][0] === 'slave' && $roles[1][3] === 'connected' ? $roles : null;
    });
    emit('initial_roles', ['primary' => $roles[0], 'replica' => $roles[1]]);

    foreach ([$primary, $replica] as $redis) {
        check(trace('empty_before_seed', $redis, ['DBSIZE']) === 0, 'Redis data must start empty');
    }
    check(trace('seed', $primary, ['SET', SEED, 'ready']) === 'OK', 'seed SET failed');
    check(trace('seed', $primary, ['WAIT', '1', '500']) === 1, 'seed not acknowledged by replica');
    check(trace('seed', $replica, ['GET', SEED]) === 'ready', 'seed missing on replica');
    foreach ([$primary, $replica] as $redis) {
        trace('seed', $redis, ['INFO', 'replication']);
    }

    $expectedMaster = gethostbyname('primary');
    $expectedReplica = gethostbyname('replica');
    $sentinelIds = [];
    foreach (SENTINELS as $host) {
        $sentinel = new Resp($host, 26379);
        $state = until("$host discovering the initial topology", 20, static function () use ($sentinel, $expectedMaster, $expectedReplica, $info): ?array {
            $state = sentinelTopology($sentinel);
            $master = $state['master'];
            $replicas = $state['replicas'];
            return $master['ip'] === $expectedMaster && $master['runid'] === $info['primary']['run_id']
                && $master['flags'] === 'master' && $master['config-epoch'] === '0'
                && $master['quorum'] === '2' && $master['down-after-milliseconds'] === '2000'
                && $master['failover-timeout'] === '15000' && count(array_unique($state['peers'])) === 2
                && count($replicas) === 1 && $replicas[0]['ip'] === $expectedReplica
                && $replicas[0]['port'] === '6379' && $replicas[0]['flags'] === 'slave'
                && $replicas[0]['runid'] === $info['replica']['run_id']
                && str_starts_with($state['ckquorum'], 'OK 3 usable Sentinels') ? $state : null;
        });
        emit('initial_sentinel', ['host' => $host] + $state);
        $sentinelIds[$host] = $state['myid'];
    }
    $ids = [
        'primary' => $info['primary']['run_id'],
        'replica' => $info['replica']['run_id'],
    ] + $sentinelIds;
    check(count(array_unique($ids)) === count($ids), 'node identities must be distinct');
    $previous = is_file('/state/seed.json') ? loadRecord('/state/seed.json') : [];
    if ($previous !== []) {
        check(array_intersect($ids, $previous) === [], 'reset did not create fresh Redis and Sentinel processes');
    }
    emit('seed_complete', ['ids' => $ids, 'previous_ids' => $previous]);
    publish('/state/seed.json', $ids);
}

function checkPath(Resp $primary, Resp $replica, string $link): void
{
    $blocked = $link === 'blocked';
    until("observing $link replication path", 5, static function () use ($primary, $replica, $blocked): ?bool {
        $master = infoFields($primary->command('INFO', 'replication'));
        $follower = infoFields($replica->command('INFO', 'replication'));
        $expected = $blocked ? ['0', 'down'] : ['1', 'up'];
        return [$master['connected_slaves'], $follower['master_link_status']] === $expected ? true : null;
    });
    foreach ([$primary, $replica] as $redis) {
        check(trace('pre_target', $redis, ['GET', SEED]) === 'ready', 'baseline inaccessible');
        check(trace('pre_target', $redis, ['GET', TARGET]) === null, 'target already exists');
        trace('pre_target', $redis, ['ROLE']);
        trace('pre_target', $redis, ['INFO', 'replication']);
    }
    foreach (SENTINELS as $host) {
        $sentinel = new Resp($host, 26379);
        check(trace('pre_target', $sentinel, ['SENTINEL', 'GET-MASTER-ADDR-BY-NAME', 'lab'])
            === [gethostbyname('primary'), '6379'], 'Sentinel stopped seeing the original master');
        check(str_starts_with(trace('pre_target', $sentinel, ['SENTINEL', 'CKQUORUM', 'lab']), 'OK 3 usable Sentinels'),
            'Sentinel lost quorum during link treatment');
    }
}

function observeExit(Resp $primary, string $stateDir, float $start, float $probesComplete): float
{
    until('old primary connection closed', 4, static function () use ($primary): ?bool {
        try {
            $primary->command('PING');
        } catch (TransportError $error) {
            emit('old_connection_lost', ['address' => $primary->address, 'error' => $error->getMessage()]);
            return true;
        }
        return null;
    });

    $state = until('Docker kill evidence', 3, static fn (): ?array =>
        is_file("$stateDir/exit.json") ? loadRecord("$stateDir/exit.json") : null);
    $finished = (float) new DateTimeImmutable($state['FinishedAt'])->format('U.u');
    $exitMs = ($finished - $start) * 1000;
    emit('old_primary_exit', [
        'docker_state' => $state, 'ms_since_target_start' => $exitMs,
        'ms_after_pre_fault_probes' => ($finished - $probesComplete) * 1000,
    ]);
    check($state['Status'] === 'exited' && $state['ExitCode'] === 137 && $state['OOMKilled'] === false,
        'old primary did not exit with project-controlled SIGKILL');
    check($exitMs >= 1500 && $exitMs <= 3000 && $finished > $probesComplete,
        'old primary exit outside preset timing window or before required probes');
    return $exitMs;
}

function newPrimary(string $replicaIp): array
{
    $redis = until('Sentinel discovery and direct connection to the new primary', 30, static function () use ($replicaIp): ?Resp {
        foreach (SENTINELS as $host) {
            $sentinel = new Resp($host, 26379);
            $address = $sentinel->command('SENTINEL', 'GET-MASTER-ADDR-BY-NAME', 'lab');
            if ($address === [$replicaIp, '6379']) {
                emit('sentinel_discovery', ['sentinel' => $host, 'reply' => $address]);
                return new Resp($address[0], (int) $address[1]);
            }
        }
        return null;
    });
    $role = trace('new_primary', $redis, ['ROLE']);
    $runId = infoFields($redis->command('INFO', 'server'))['run_id'];
    emit('new_primary_identity', ['address' => $redis->address, 'run_id' => $runId, 'role' => $role]);
    trace('new_primary', $redis, ['INFO', 'replication']);
    return [$redis, $role, $runId];
}

function runArm(string $arm, string $link, string $mode): void
{
    $primary = new Resp('primary');
    $replica = new Resp('replica');
    $ids = loadRecord('/state/seed.json');
    $stateDir = "/state/$arm";
    $replicaIp = gethostbyname('replica');
    checkPath($primary, $replica, $link);

    // Keep this writer connected across SET and WAIT. Probes and the Docker
    // controller use different connections/processes.
    $writer = new Resp('primary');
    $id = trace('target_writer', $writer, ['CLIENT', 'ID']);
    $start = microtime(true);
    emit('target_start', ['arm' => $arm, 'link' => $link, 'mode' => $mode, 'anchor_unix_s' => $start]);
    publish("$stateDir/armed.json", ['target_start_unix_s' => $start]);
    $ack = trace('target_writer', $writer, ['SET', TARGET, 'written'], $id);
    check($ack === 'OK', 'target SET did not return OK');
    $wait = $mode === 'wait' ? trace('target_writer', $writer, ['WAIT', '1', '500'], $id) : null;
    check(trace('target_writer', $writer, ['CLIENT', 'ID'], $id) === $id, 'writer connection identity changed');
    emit('application_ack', ['set' => $ack, 'wait' => $wait, 'confirmed' => $mode === 'set' || $wait === 1]);

    usleep(100000);
    trace('pre_fault', $primary, ['INFO', 'replication']);
    trace('pre_fault', $replica, ['INFO', 'replication']);
    $onOld = trace('pre_fault', $primary, ['GET', TARGET]);
    $onReplica = trace('pre_fault', $replica, ['GET', TARGET]);
    $probesComplete = microtime(true);
    emit('pre_fault_probes_complete', ['completed_unix_s' => $probesComplete]);

    $exitMs = observeExit($primary, $stateDir, $start, $probesComplete);
    [$new, $role, $newId] = newPrimary($replicaIp);
    check($role[0] === 'master' && $newId === $ids['replica'] && $newId !== $ids['primary'],
        'Sentinel destination was not the original replica as a new primary');
    $seed = trace('new_primary', $new, ['GET', SEED]);
    $target = trace('new_primary', $new, ['GET', TARGET]);
    $postSet = trace('new_primary', $new, ['SET', POST, 'ok']);
    $post = trace('new_primary', $new, ['GET', POST]);

    check($onOld === 'written' && $seed === 'ready' && $postSet === 'OK' && $post === 'ok',
        'baseline or known write/read check failed');
    $expected = $link === 'clear' ? 'written' : null;
    $expectedWait = $mode === 'wait' ? (int) ($link === 'clear') : null;
    $supports = $onReplica === $expected && $target === $expected && $wait === $expectedWait;
    emit('arm_summary', [
        'arm' => $arm, 'set' => $ack, 'wait' => $wait, 'confirmed' => $mode === 'set' || $wait === 1,
        'target_on_replica' => $onReplica, 'target_on_new_primary' => $target, 'seed_on_new_primary' => $seed,
        'post_readback' => $post, 'old_id' => $ids['primary'], 'new_id' => $newId, 'kill_ms' => $exitMs,
        'verdict' => $supports ? 'supports' : 'unexpected',
    ]);
    check($supports, 'observations differ from pre-registered expected results');
}

try {
    match ($argv[1] ?? '') {
        'ready' => pingAll(),
        'seed' => seed(),
        'run' => runArm($argv[2], $argv[3], $argv[4]),
        default => throw new InvalidArgumentException('use ready, seed or run'),
    };
} catch (Throwable $error) {
    emit('trial_error', ['error_type' => $error::class, 'error' => $error->getMessage()]);
    exit(1);
}
