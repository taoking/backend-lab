<?php

declare(strict_types=1);

use Composer\InstalledVersions;
use PhpAmqpLib\Channel\AMQPChannel;
use PhpAmqpLib\Connection\AMQPStreamConnection;
use PhpAmqpLib\Message\AMQPMessage;
use PhpAmqpLib\Wire\AMQPTable;

require __DIR__ . '/vendor/autoload.php';

const VHOST = 'dlx-recovery';
const DEAD_KEY = 'delivery.failed';
const BODY = 'order-001';
const BEFORE_SECONDS = 2;
const RECOVERY_SECONDS = 10;
const CONTROL_SECONDS = 4;

function record(string $event, array $fields = []): void
{
    echo json_encode(['event' => $event] + $fields, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES), PHP_EOL;
}

function names(string $group): array
{
    if (!in_array($group, ['a', 'b'], true)) {
        throw new InvalidArgumentException('Expected group a or b.');
    }
    return ["lab06.$group.source", "lab06.$group.dead", "lab06.$group.dlq"];
}

function seed(AMQPChannel $channel, string $group): void
{
    [$source, $exchange, $target] = names($group);
    $channel->exchange_declare($exchange, 'direct', false, true, false);
    $channel->queue_declare($source, false, true, false, false, false, new AMQPTable(['x-queue-type' => 'quorum']));
    $channel->queue_declare($target, false, true, false, false, false, new AMQPTable(['x-queue-type' => 'classic']));
    record('topology_declared', ['group' => $group, 'source' => $source, 'exchange' => $exchange, 'target' => $target]);
}

function verify(string $group, string $phase, string $queuestext, string $bindingstext): void
{
    [$source, $exchange, $target] = names($group);
    $queues = array_column(json_decode($queuestext, true, flags: JSON_THROW_ON_ERROR), null, 'name');
    $bindings = array_values(array_filter(
        json_decode($bindingstext, true, flags: JSON_THROW_ON_ERROR),
        static fn (array $binding): bool => $binding['source_name'] === $exchange,
    ));
    $expectedBinding = [
        'source_name' => $exchange,
        'destination_name' => $target,
        'destination_kind' => 'queue',
        'routing_key' => DEAD_KEY,
    ];
    record('broker_topology', [
        'group' => $group, 'phase' => $phase, 'queues' => [$queues[$source] ?? null, $queues[$target] ?? null],
        'dead_bindings' => $bindings,
    ]);
    if ($bindings != ($phase === 'before' ? [] : [$expectedBinding])) {
        throw new RuntimeException("Unexpected dead-letter bindings in group $group.");
    }
    foreach ([$source => 'quorum', $target => 'classic'] as $name => $type) {
        $queue = $queues[$name] ?? null;
        if ($queue === null || $queue['type'] !== $type || !$queue['durable'] || $queue['consumers'] !== 0
            || !empty($queue['operator_policy']) || ($queue['policy'] ?? '') !== ($name === $source ? "lab06-$group" : '')) {
            throw new RuntimeException("Unexpected queue configuration for $name.");
        }
        if ($phase === 'before' && ($queue['messages_ready'] !== 0 || $queue['messages_unacknowledged'] !== 0)) {
            throw new RuntimeException("Expected an empty queue $name.");
        }
    }
}

function publish(AMQPChannel $channel, string $queue, string $id): void
{
    $callbacks = [];
    $capture = static function (string $kind, AMQPMessage $message, array $details = []) use (&$callbacks): void {
        $receivedId = $message->get('message_id');
        $callbacks[] = [$kind, $receivedId];
        record('publisher_callback', ['kind' => $kind, 'message_id' => $receivedId] + $details);
    };
    $channel->set_ack_handler(static fn (AMQPMessage $message) => $capture('ack', $message));
    $channel->set_nack_handler(static fn (AMQPMessage $message) => $capture('nack', $message));
    $channel->set_return_listener(
        static fn (int $code, string $reason, string $exchange, string $key, AMQPMessage $message) =>
            $capture('return', $message, ['reply_code' => $code, 'reply_text' => $reason]),
    );
    $channel->confirm_select();
    record('publish', ['queue' => $queue, 'message_id' => $id, 'body' => BODY, 'mandatory' => true]);
    $channel->basic_publish(new AMQPMessage(BODY, [
        'message_id' => $id, 'delivery_mode' => AMQPMessage::DELIVERY_MODE_PERSISTENT,
    ]), '', $queue, true);
    $channel->wait_for_pending_acks_returns(5);
    if ($callbacks !== [['ack', $id]]) {
        throw new RuntimeException("Expected one positive publisher confirm and no Return for $id.");
    }
}

function reject(AMQPChannel $channel, string $group, string $phase): void
{
    [$source] = names($group);
    if (!in_array($phase, ['original', 'control'], true)) {
        throw new InvalidArgumentException('Expected original or control.');
    }
    $id = "$group-$phase";
    publish($channel, $source, $id);
    $message = $channel->basic_get($source, false);
    if ($message === null || $message->get('message_id') !== $id || $message->getBody() !== BODY) {
        throw new RuntimeException("Unexpected source delivery for $id.");
    }
    record('source_delivery', ['queue' => $source, 'message_id' => $id, 'body' => $message->getBody()]);
    $message->reject(requeue: false);
    record('source_response', ['message_id' => $id, 'method' => 'basic.reject', 'requeue' => false]);
}

function observe(AMQPChannel $channel, string $group, string $phase, int $seconds): void
{
    [$source, , $target] = names($group);
    $start = hrtime(true);
    $deadline = $start + $seconds * 1_000_000_000;
    $counts = ["$group-original" => 0, "$group-control" => 0];
    $emptyPolls = 0;
    while (hrtime(true) < $deadline) {
        $message = $channel->basic_get($target, false);
        if ($message === null) {
            ++$emptyPolls;
            usleep(100_000);
            continue;
        }
        $id = $message->get('message_id');
        $death = $message->has('application_headers')
            ? $message->get('application_headers')->getNativeData()['x-death'] ?? []
            : [];
        record('target_delivery', [
            'group' => $group, 'phase' => $phase, 'queue' => $target, 'message_id' => $id, 'body' => $message->getBody(),
            'x-death' => $death, 'elapsed_ms' => round((hrtime(true) - $start) / 1_000_000, 1),
        ]);
        if (!isset($counts[$id]) || $message->getBody() !== BODY || count($death) !== 1
            || ($death[0]['queue'] ?? null) !== $source || ($death[0]['reason'] ?? null) !== 'rejected'
            || ($death[0]['count'] ?? null) !== 1) {
            throw new RuntimeException("Unexpected id, payload or x-death in group $group.");
        }
        $counts[$id]++;
        $message->ack();
    }
    record('observation', [
        'group' => $group, 'phase' => $phase, 'window_seconds' => $seconds, 'deliveries' => $counts,
        'empty_polls' => $emptyPolls,
    ]);
    if (($phase === 'before' && array_sum($counts) !== 0)
        || ($phase === 'control' && $counts["$group-control"] < 1)) {
        throw new RuntimeException("Invalid $phase observation in group $group.");
    }
}

try {
    $command = $argv[1] ?? '';
    $group = $argv[2] ?? '';
    if ($command === 'verify') {
        verify($group, $argv[3], $argv[4], $argv[5]);
        exit(0);
    }
    $connection = new AMQPStreamConnection(
        '127.0.0.1', 13656, 'lab', 'lab-local-only', VHOST,
        connection_timeout: 2.0, read_write_timeout: 8.0, channel_rpc_timeout: 5.0,
    );
    $channel = $connection->channel();
    switch ($command) {
        case 'probe':
            [$queue] = $channel->queue_declare('', false, false, true, true);
            publish($channel, $queue, 'ready');
            $message = $channel->basic_get($queue, false);
            if ($message === null || $message->get('message_id') !== 'ready') {
                throw new RuntimeException('Readiness round trip did not return the probe.');
            }
            $message->ack();
            record('amqp_ready', [
                'vhost' => VHOST, 'broker_version' => $connection->getServerProperties()['version'],
                'php_version' => PHP_VERSION, 'php_amqplib' => InstalledVersions::getPrettyVersion('php-amqplib/php-amqplib'),
            ]);
            break;
        case 'seed':
            seed($channel, $group);
            break;
        case 'reject':
            reject($channel, $group, $argv[3]);
            break;
        case 'before':
            observe($channel, $group, 'before', BEFORE_SECONDS);
            break;
        case 'recover':
            [, $exchange, $target] = names($group);
            $channel->queue_bind($target, $exchange, DEAD_KEY);
            record('binding_restored', ['group' => $group, 'exchange' => $exchange, 'target' => $target, 'routing_key' => DEAD_KEY]);
            observe($channel, $group, 'recovery', RECOVERY_SECONDS);
            break;
        case 'control':
            reject($channel, $group, 'control');
            observe($channel, $group, 'control', CONTROL_SECONDS);
            break;
        case 'reset':
            [$source, $exchange, $target] = names($group);
            $channel->queue_delete($source);
            $channel->queue_delete($target);
            $channel->exchange_delete($exchange);
            record('topology_deleted', ['group' => $group, 'source' => $source, 'exchange' => $exchange, 'target' => $target]);
            break;
        default:
            throw new InvalidArgumentException('Unknown experiment step.');
    }
    $channel->close();
    $connection->close();
} catch (Throwable $error) {
    fwrite(STDERR, $error::class . ': ' . $error->getMessage() . PHP_EOL);
    exit(1);
}
