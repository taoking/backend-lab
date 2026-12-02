<?php

declare(strict_types=1);

use PhpAmqpLib\Channel\AMQPChannel;
use PhpAmqpLib\Connection\AMQPStreamConnection;
use PhpAmqpLib\Exception\AMQPTimeoutException;
use PhpAmqpLib\Message\AMQPMessage;
use PhpAmqpLib\Wire\AMQPTable;

require __DIR__ . '/vendor/autoload.php';

const VHOST = 'prefetch-backlog';
const EXCHANGE = 'lab04.work';
const MESSAGE_COUNT = 200;
const PAYLOAD_BYTES = 1024;
const FAST_DELAY_US = 10_000;   // 快消费者单条处理耗时：10 ms
const SLOW_DELAY_US = 100_000;  // 慢消费者单条处理耗时：100 ms

// 三档对照：唯一自变量为每消费者 basic.qos 的 prefetch_count（global=false）
const GROUPS = [
    'A' => ['queue' => 'q_prefetch_0',  'prefetch' => 0,  'unacked_bound' => null, 'per_consumer_bound' => null],
    'B' => ['queue' => 'q_prefetch_1',  'prefetch' => 1,  'unacked_bound' => 2,    'per_consumer_bound' => 1],
    'C' => ['queue' => 'q_prefetch_10', 'prefetch' => 10, 'unacked_bound' => 20,   'per_consumer_bound' => 10],
];

function connect(): AMQPStreamConnection
{
    return new AMQPStreamConnection(
        '127.0.0.1',
        13656,
        'lab',
        'lab-local-only',
        VHOST,
        connection_timeout: 2.0,
        read_write_timeout: 30.0,
        channel_rpc_timeout: 10.0,
    );
}

function record(string $event, array $fields = []): void
{
    echo json_encode(['event' => $event] + $fields, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES), PHP_EOL;
}

function groupConfig(string $group): array
{
    if (!isset(GROUPS[$group])) {
        throw new InvalidArgumentException("Unknown group: $group (expected A, B or C).");
    }
    return GROUPS[$group];
}

function expectedMessageIds(): array
{
    $ids = [];
    for ($i = 1; $i <= MESSAGE_COUNT; $i++) {
        $ids[] = sprintf('msg-%04d', $i);
    }
    return $ids;
}

function seed(AMQPChannel $channel): void
{
    $channel->exchange_declare(EXCHANGE, 'direct', false, true, false);
    $queues = [];
    foreach (GROUPS as $group => $cfg) {
        $queue = $cfg['queue'];
        $channel->queue_declare($queue, false, true, false, false, false, new AMQPTable(['x-queue-type' => 'quorum']));
        $channel->queue_bind($queue, EXCHANGE, $queue);
        $queues[$group] = ['queue' => $queue, 'prefetch' => $cfg['prefetch']];
    }
    record('topology_declared', [
        'vhost' => VHOST,
        'exchange' => EXCHANGE,
        'queues' => $queues,
        'message_count' => MESSAGE_COUNT,
        'payload_bytes' => PAYLOAD_BYTES,
        'fast_delay_ms' => FAST_DELAY_US / 1000,
        'slow_delay_ms' => SLOW_DELAY_US / 1000,
    ]);
}

function verifyTopology(string $phase, string $queuesJson, string $bindingsJson): void
{
    $queues = array_column(json_decode($queuesJson, true, flags: JSON_THROW_ON_ERROR), null, 'name');
    $bindings = json_decode($bindingsJson, true, flags: JSON_THROW_ON_ERROR);

    if ($phase === 'seed') {
        $workBindings = array_values(array_filter(
            $bindings,
            static fn (array $b): bool => $b['source_name'] === EXCHANGE,
        ));
        usort($workBindings, static fn (array $a, array $b): int => $a['destination_name'] <=> $b['destination_name']);

        $expectedBindings = [];
        foreach (GROUPS as $cfg) {
            $expectedBindings[] = [
                'source_name' => EXCHANGE,
                'destination_name' => $cfg['queue'],
                'destination_kind' => 'queue',
                'routing_key' => $cfg['queue'],
            ];
        }
        usort($expectedBindings, static fn (array $a, array $b): int => $a['destination_name'] <=> $b['destination_name']);

        record('broker_topology', ['phase' => $phase, 'queues' => $queues, 'bindings' => $workBindings]);
        if ($workBindings != $expectedBindings) {
            throw new RuntimeException('Work exchange bindings do not match the experiment topology.');
        }
        foreach (GROUPS as $cfg) {
            assertEmptyQuorumQueue($queues, $cfg['queue']);
        }
        return;
    }

    if (preg_match('/^(pre|post)-([ABC])$/', $phase, $matches) === 1) {
        $stage = $matches[1];
        $group = $matches[2];
        $queueName = GROUPS[$group]['queue'];
        assertEmptyQuorumQueue($queues, $queueName);
        record('broker_queue_check', [
            'phase' => $phase,
            'group' => $group,
            'queue' => $queueName,
            'type' => $queues[$queueName]['type'],
            'durable' => $queues[$queueName]['durable'],
            'messages_ready' => $queues[$queueName]['messages_ready'],
            'messages_unacknowledged' => $queues[$queueName]['messages_unacknowledged'],
            'consumers' => $queues[$queueName]['consumers'],
        ]);
        return;
    }

    throw new InvalidArgumentException("Unsupported verify phase: $phase");
}

function assertEmptyQuorumQueue(array $queues, string $name): void
{
    $queue = $queues[$name] ?? null;
    if ($queue === null
        || $queue['type'] !== 'quorum'
        || $queue['durable'] !== true
        || $queue['messages_ready'] !== 0
        || $queue['messages_unacknowledged'] !== 0
        || $queue['consumers'] !== 0
        || !empty($queue['policy'])
        || !empty($queue['operator_policy'])) {
        $actual = $queue === null ? 'missing' : json_encode($queue, JSON_UNESCAPED_SLASHES);
        throw new RuntimeException(
            "Queue $name must be an empty durable quorum queue with 0 consumers and no policy (actual: $actual)."
        );
    }
}

function queueStats(string $queueName, string $queuesJson): void
{
    $queues = array_column(json_decode($queuesJson, true, flags: JSON_THROW_ON_ERROR), null, 'name');
    $q = $queues[$queueName] ?? null;
    if ($q === null) {
        throw new RuntimeException("Queue $queueName not found in broker list_queues.");
    }
    printf("%d %d %d\n", (int) $q['messages_ready'], (int) $q['messages_unacknowledged'], (int) $q['consumers']);
}

function passiveStats(AMQPChannel $channel, string $queueName): void
{
    // AMQP 原生 passive declare 直接读取 Quorum 队列 Leader 实时状态（无 5s stats 刷新延迟）
    [, $ready, $consumers] = $channel->queue_declare($queueName, true);
    printf("%d %d\n", (int) $ready, (int) $consumers);
}

function channelStats(string $channelsJson): void
{
    // rabbitmqctl list_channels 直接向实时 rabbit_channel 进程采集各消费者在途未确认数
    $channels = json_decode($channelsJson, true, flags: JSON_THROW_ON_ERROR);
    $perConsumer = [];
    foreach ($channels as $ch) {
        if (($ch['vhost'] ?? '') === VHOST && (int) ($ch['consumer_count'] ?? 0) > 0) {
            $perConsumer[] = (int) ($ch['messages_unacknowledged'] ?? 0);
        }
    }
    rsort($perConsumer);
    $totalUnacked = array_sum($perConsumer);
    $maxPerConsumer = $perConsumer === [] ? 0 : max($perConsumer);
    printf("%d %d %s\n", $totalUnacked, $maxPerConsumer, json_encode($perConsumer, JSON_THROW_ON_ERROR));
}

function consume(
    AMQPChannel $channel,
    string $group,
    string $role,
    string $stopFile,
    string $reportFile,
    string $ackLogFile,
): void {
    $cfg = groupConfig($group);
    $queue = $cfg['queue'];
    $prefetch = $cfg['prefetch'];
    $delayUs = match ($role) {
        'fast' => FAST_DELAY_US,
        'slow' => SLOW_DELAY_US,
        default => throw new InvalidArgumentException("Unknown consumer role: $role"),
    };

    $ackLog = fopen($ackLogFile, 'wb');
    if ($ackLog === false) {
        throw new RuntimeException("Unable to open ack log file: $ackLogFile");
    }

    // 核心变量：global=false 表示每消费者独立生效；prefetch=0 表示不限在途未确认数
    $channel->basic_qos(0, $prefetch, false);

    $ackedIds = [];
    $inFlight = 0;
    $maxInFlight = 0;
    $firstReceivedAt = null;
    $lastAckedAt = null;

    // 手动确认模式（no_ack=false）：必须完成模拟耗时后显式 basic.ack
    $consumerTag = $channel->basic_consume(
        $queue,
        "lab04-{$group}-{$role}",
        false,
        false,
        false,
        false,
        static function (AMQPMessage $message) use (
            $delayUs,
            $ackLog,
            &$ackedIds,
            &$inFlight,
            &$maxInFlight,
            &$firstReceivedAt,
            &$lastAckedAt,
        ): void {
            $now = microtime(true);
            $firstReceivedAt ??= $now;

            $id = $message->has('message_id') ? (string) $message->get('message_id') : '';
            if ($id === '' || strlen($message->getBody()) !== PAYLOAD_BYTES) {
                throw new RuntimeException("Unexpected message payload or missing message_id: '$id'.");
            }

            $inFlight++;
            if ($inFlight > $maxInFlight) {
                $maxInFlight = $inFlight;
            }

            // 模拟快/慢消费者业务处理耗时
            usleep($delayUs);

            $message->ack();
            $lastAckedAt = microtime(true);
            $ackedIds[] = $id;
            fwrite($ackLog, "1\n");
            fflush($ackLog);
            $inFlight--;
        },
    );

    // 持续消费直到编排端确认 200 条全部 ACK 且 Broker Ready/Unacked 双归零
    while (!file_exists($stopFile)) {
        try {
            $channel->wait(null, false, 0.05);
        } catch (AMQPTimeoutException) {
            // 50 ms 空等超时，返回循环检查停止标志
        }
        if (!$channel->is_consuming()) {
            throw new RuntimeException("Consumer $group/$role lost its subscription unexpectedly.");
        }
    }

    fclose($ackLog);
    $channel->basic_cancel($consumerTag);

    $activeMs = ($firstReceivedAt !== null && $lastAckedAt !== null)
        ? round(($lastAckedAt - $firstReceivedAt) * 1000, 1)
        : 0.0;

    $report = [
        'group' => $group,
        'role' => $role,
        'queue' => $queue,
        'prefetch' => $prefetch,
        'delay_ms' => $delayUs / 1000,
        'acked_count' => count($ackedIds),
        'client_in_flight_peak' => $maxInFlight,
        'first_received_at' => $firstReceivedAt,
        'last_acked_at' => $lastAckedAt,
        'active_duration_ms' => $activeMs,
        'acked_ids' => $ackedIds,
    ];
    file_put_contents($reportFile, json_encode($report, JSON_THROW_ON_ERROR));
}

function publish(AMQPChannel $channel, string $group, string $reportFile, string $doneFile): void
{
    $cfg = groupConfig($group);
    $queue = $cfg['queue'];

    $acked = 0;
    $nacked = 0;
    $returned = 0;

    $channel->set_ack_handler(static function () use (&$acked): void {
        $acked++;
    });
    $channel->set_nack_handler(static function () use (&$nacked): void {
        $nacked++;
    });
    $channel->set_return_listener(static function () use (&$returned): void {
        $returned++;
    });

    // 开启 Publisher Confirm，确保 200 条持久化消息全部获 Broker 确认
    $channel->confirm_select();

    $publishStart = microtime(true);
    foreach (expectedMessageIds() as $id) {
        $body = str_pad($id . '|', PAYLOAD_BYTES, 'x');
        $message = new AMQPMessage($body, [
            'message_id' => $id,
            'delivery_mode' => AMQPMessage::DELIVERY_MODE_PERSISTENT,
        ]);
        $channel->basic_publish($message, EXCHANGE, $queue, true);
    }
    $channel->wait_for_pending_acks_returns(15);
    $publishEnd = microtime(true);

    if ($acked !== MESSAGE_COUNT || $nacked !== 0 || $returned !== 0) {
        throw new RuntimeException(
            "Group $group publish confirm failed: acked=$acked nacked=$nacked returned=$returned"
        );
    }

    $report = [
        'group' => $group,
        'queue' => $queue,
        'published' => MESSAGE_COUNT,
        'confirmed_acks' => $acked,
        'nacks' => $nacked,
        'returns' => $returned,
        'payload_bytes' => PAYLOAD_BYTES,
        'publish_start' => $publishStart,
        'publish_end' => $publishEnd,
        'publish_duration_ms' => round(($publishEnd - $publishStart) * 1000, 1),
    ];
    file_put_contents($reportFile, json_encode($report, JSON_THROW_ON_ERROR));
    file_put_contents($doneFile, "ok\n");
}

function summarize(string $group, string $pubFile, string $fastFile, string $slowFile, string $samplesFile): void
{
    $cfg = groupConfig($group);
    $pub = json_decode((string) file_get_contents($pubFile), true, flags: JSON_THROW_ON_ERROR);
    $fast = json_decode((string) file_get_contents($fastFile), true, flags: JSON_THROW_ON_ERROR);
    $slow = json_decode((string) file_get_contents($slowFile), true, flags: JSON_THROW_ON_ERROR);

    $samples = [];
    foreach (file($samplesFile, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES) as $line) {
        $samples[] = json_decode($line, true, flags: JSON_THROW_ON_ERROR);
    }
    if ($samples === []) {
        throw new RuntimeException("Group $group captured zero broker samples.");
    }

    $fastIds = $fast['acked_ids'];
    $slowIds = $slow['acked_ids'];
    $fastUnique = array_values(array_unique($fastIds));
    $slowUnique = array_values(array_unique($slowIds));
    $overlap = array_values(array_intersect($fastUnique, $slowUnique));
    $union = array_values(array_unique(array_merge($fastUnique, $slowUnique)));
    sort($union);

    $expected = expectedMessageIds();
    $missing = array_values(array_diff($expected, $union));
    $unexpected = array_values(array_diff($union, $expected));

    $readyPeak = max(array_column($samples, 'ready'));
    $unackedPeak = max(array_column($samples, 'unacked'));
    $perConsumerUnackedPeak = max(array_column($samples, 'per_consumer_max'));
    $lastSample = $samples[array_key_last($samples)];

    $endTimestamps = array_filter([$fast['last_acked_at'], $slow['last_acked_at']], static fn ($v): bool => $v !== null);
    if ($endTimestamps === []) {
        throw new RuntimeException("Group $group recorded no consumer ACK timestamps.");
    }
    $lastAckAt = max($endTimestamps);
    $drainMs = round(($lastAckAt - $pub['publish_start']) * 1000, 1);
    $fastFinishMs = $fast['last_acked_at'] !== null ? round(($fast['last_acked_at'] - $pub['publish_start']) * 1000, 1) : 0.0;
    $slowFinishMs = $slow['last_acked_at'] !== null ? round(($slow['last_acked_at'] - $pub['publish_start']) * 1000, 1) : 0.0;
    $fastIdleTailMs = $fast['last_acked_at'] !== null ? round(max(0.0, $lastAckAt - $fast['last_acked_at']) * 1000, 1) : 0.0;

    record('publish_complete', [
        'group' => $group,
        'queue' => $pub['queue'],
        'published' => $pub['published'],
        'confirmed_acks' => $pub['confirmed_acks'],
        'nacks' => $pub['nacks'],
        'returns' => $pub['returns'],
        'payload_bytes' => $pub['payload_bytes'],
        'publish_duration_ms' => $pub['publish_duration_ms'],
    ]);

    record('broker_samples', [
        'group' => $group,
        'queue' => $cfg['queue'],
        'prefetch' => $cfg['prefetch'],
        'sample_source' => 'passive_queue_declare+list_channels',
        'sample_count' => count($samples),
        'ready_peak' => $readyPeak,
        'unacked_peak' => $unackedPeak,
        'per_consumer_unacked_peak' => $perConsumerUnackedPeak,
        'samples' => $samples,
    ]);

    $withinBound = $cfg['unacked_bound'] === null ? null : ($unackedPeak <= $cfg['unacked_bound']);
    $withinPerConsumerBound = $cfg['per_consumer_bound'] === null
        ? null
        : ($perConsumerUnackedPeak <= $cfg['per_consumer_bound']);

    record('group_summary', [
        'group' => $group,
        'queue' => $cfg['queue'],
        'prefetch' => $cfg['prefetch'],
        'published_confirmed' => $pub['confirmed_acks'],
        'fast_acked' => count($fastIds),
        'slow_acked' => count($slowIds),
        'fast_share_pct' => round(count($fastIds) / MESSAGE_COUNT * 100, 1),
        'slow_share_pct' => round(count($slowIds) / MESSAGE_COUNT * 100, 1),
        'fast_client_in_flight_peak' => $fast['client_in_flight_peak'],
        'slow_client_in_flight_peak' => $slow['client_in_flight_peak'],
        'broker_ready_peak' => $readyPeak,
        'broker_unacked_peak' => $unackedPeak,
        'broker_per_consumer_unacked_peak' => $perConsumerUnackedPeak,
        'expected_unacked_bound' => $cfg['unacked_bound'],
        'within_unacked_bound' => $withinBound,
        'expected_per_consumer_bound' => $cfg['per_consumer_bound'],
        'within_per_consumer_bound' => $withinPerConsumerBound,
        'drain_duration_ms' => $drainMs,
        'fast_finish_ms' => $fastFinishMs,
        'slow_finish_ms' => $slowFinishMs,
        'fast_idle_tail_ms' => $fastIdleTailMs,
        'integrity' => [
            'fast_duplicates' => count($fastIds) - count($fastUnique),
            'slow_duplicates' => count($slowIds) - count($slowUnique),
            'overlap_count' => count($overlap),
            'union_count' => count($union),
            'missing_count' => count($missing),
            'unexpected_count' => count($unexpected),
            'final_broker_ready' => $lastSample['ready'],
            'final_broker_unacked' => $lastSample['unacked'],
        ],
    ]);

    if (count($fastIds) !== count($fastUnique)
        || count($slowIds) !== count($slowUnique)
        || count($overlap) !== 0
        || count($union) !== MESSAGE_COUNT
        || count($missing) !== 0
        || count($unexpected) !== 0
        || $lastSample['ready'] !== 0
        || $lastSample['unacked'] !== 0) {
        throw new RuntimeException("Group $group failed message completeness or broker zeroing check.");
    }
}

function resetTopology(AMQPChannel $channel): void
{
    $deletedQueues = [];
    foreach (GROUPS as $cfg) {
        $channel->queue_delete($cfg['queue']);
        $deletedQueues[] = $cfg['queue'];
    }
    $channel->exchange_delete(EXCHANGE);
    record('topology_deleted', ['exchange' => EXCHANGE, 'queues' => $deletedQueues]);
}

try {
    $command = $argv[1] ?? '';

    // 无需建立 AMQP 连接的纯计算/校验命令
    if ($command === 'verify') {
        verifyTopology($argv[2], $argv[3], $argv[4]);
        exit(0);
    }
    if ($command === 'queue-stats') {
        queueStats($argv[2], $argv[3]);
        exit(0);
    }
    if ($command === 'channel-stats') {
        channelStats($argv[2]);
        exit(0);
    }
    if ($command === 'summarize') {
        summarize($argv[2], $argv[3], $argv[4], $argv[5], $argv[6]);
        exit(0);
    }
    if ($command === 'now-ms') {
        echo (int) round(microtime(true) * 1000), PHP_EOL;
        exit(0);
    }

    $connection = connect();
    $channel = $connection->channel();
    switch ($command) {
        case 'probe':
            record('amqp_ready', [
                'vhost' => VHOST,
                'broker_version' => $connection->getServerProperties()['version'],
                'php_version' => PHP_VERSION,
            ]);
            break;
        case 'seed':
            seed($channel);
            break;
        case 'passive-stats':
            passiveStats($channel, $argv[2]);
            break;
        case 'consume':
            consume($channel, $argv[2], $argv[3], $argv[4], $argv[5], $argv[6]);
            break;
        case 'publish':
            publish($channel, $argv[2], $argv[3], $argv[4]);
            break;
        case 'reset':
            resetTopology($channel);
            break;
        default:
            throw new InvalidArgumentException(
                'Expected probe, seed, verify, queue-stats, consume, publish, summarize, now-ms or reset.'
            );
    }
    $channel->close();
    $connection->close();
} catch (Throwable $error) {
    fwrite(STDERR, $error::class . ': ' . $error->getMessage() . PHP_EOL);
    exit(1);
}
