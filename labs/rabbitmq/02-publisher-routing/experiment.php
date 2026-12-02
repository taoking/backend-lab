<?php

declare(strict_types=1);

use PhpAmqpLib\Channel\AMQPChannel;
use PhpAmqpLib\Connection\AMQPStreamConnection;
use PhpAmqpLib\Exception\AMQPTimeoutException;
use PhpAmqpLib\Message\AMQPMessage;
use PhpAmqpLib\Wire\AMQPTable;

require __DIR__ . '/vendor/autoload.php';

const VHOST = 'publisher-routing';
const EXCHANGE = 'lab02.orders';
const QUEUE = 'lab02.target';
const BOUND_KEY = 'order.ready';
const UNBOUND_KEY = 'order.unbound';
const BODY = 'order-001';

function connect(): AMQPStreamConnection
{
    return new AMQPStreamConnection(
        '127.0.0.1',
        13656,
        'lab',
        'lab-local-only',
        VHOST,
        connection_timeout: 2.0,
        read_write_timeout: 8.0,
        channel_rpc_timeout: 5.0,
    );
}

function record(string $event, array $fields = []): void
{
    echo json_encode(['event' => $event] + $fields, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES), PHP_EOL;
}

function seed(AMQPChannel $channel): void
{
    $channel->exchange_declare(EXCHANGE, 'direct', false, true, false);
    [, $ready, $consumers] = $channel->queue_declare(
        QUEUE, false, true, false, false, false, new AMQPTable(['x-queue-type' => 'classic']),
    );
    $channel->queue_bind(QUEUE, EXCHANGE, BOUND_KEY);
    record('seeded', ['exchange' => EXCHANGE, 'queue' => QUEUE, 'messages_ready' => $ready, 'consumers' => $consumers]);
    if ($ready !== 0 || $consumers !== 0) {
        throw new RuntimeException('The target queue must start empty and have no consumers.');
    }
}

function verifyTopology(): void
{
    $bindings = json_decode(stream_get_contents(STDIN), true, flags: JSON_THROW_ON_ERROR);
    $matched = array_values(array_filter($bindings, static fn (array $binding): bool =>
        $binding['source_name'] === EXCHANGE
    ));
    record('bindings', ['exchange' => EXCHANGE, 'bindings' => $matched]);
    if (
        count($matched) !== 1
        || $matched[0]['destination_name'] !== QUEUE
        || $matched[0]['destination_kind'] !== 'queue'
        || $matched[0]['routing_key'] !== BOUND_KEY
    ) {
        throw new RuntimeException('The experiment exchange must have exactly its intended queue binding.');
    }
}

function publishCase(
    AMQPChannel $channel,
    string $group,
    string $messageId,
    string $routingKey,
    bool $mandatory,
    int &$sequence,
): array {
    $kinds = [];
    $reports = [];
    $capture = static function (string $kind, AMQPMessage $message, array $extra = [])
        use ($group, &$sequence, &$kinds, &$reports): void {
        $fields = [
            'group' => $group,
            'sequence' => ++$sequence,
            'kind' => $kind,
            'message_id' => $message->get('message_id'),
        ] + $extra;
        $reports[] = $fields;
        $kinds[] = $kind;
        record('publisher_callback', $fields);
    };
    $channel->set_ack_handler(static fn (AMQPMessage $message) => $capture('ack', $message));
    $channel->set_nack_handler(static fn (AMQPMessage $message) => $capture('nack', $message));
    $channel->set_return_listener(
        static fn (int $code, string $reason, string $exchange, string $key, AMQPMessage $message) =>
            $capture('return', $message, [
                'reply_code' => $code, 'reply_text' => $reason, 'exchange' => $exchange, 'routing_key' => $key,
            ]),
    );

    $channel->confirm_select();
    $message = new AMQPMessage(BODY, [
        'message_id' => $messageId, 'delivery_mode' => AMQPMessage::DELIVERY_MODE_PERSISTENT,
    ]);
    record('publish', [
        'group' => $group, 'message_id' => $messageId, 'exchange' => EXCHANGE,
        'routing_key' => $routingKey, 'mandatory' => $mandatory, 'body' => BODY,
    ]);
    $channel->basic_publish($message, EXCHANGE, $routingKey, $mandatory);
    $channel->wait_for_pending_acks_returns(5);

    // ACK 后短暂继续收取帧，给迟到的 Return 留出观测窗口。
    $deadline = hrtime(true) + 250_000_000;
    while (($seconds = ($deadline - hrtime(true)) / 1_000_000_000) > 0) {
        try {
            $channel->wait(null, false, $seconds);
        } catch (AMQPTimeoutException) {
            break;
        }
    }
    return [$kinds, $reports];
}

function verifyDelivery(AMQPChannel $channel, string $group, ?string $expectedId): void
{
    $delivered = $channel->basic_get(QUEUE, false);
    if ($delivered === null) {
        record('queue_get', ['group' => $group, 'queue' => QUEUE, 'delivery' => 'empty']);
        if ($expectedId !== null) {
            throw new RuntimeException("Group $group did not deliver the positive control.");
        }
        return;
    }

    $id = $delivered->get('message_id');
    $body = $delivered->getBody();
    record('queue_get', ['group' => $group, 'queue' => QUEUE, 'delivery' => 'message', 'message_id' => $id, 'body' => $body]);
    if ($id !== $expectedId || $body !== BODY) {
        throw new RuntimeException("Group $group delivered an unexpected message.");
    }
    $delivered->ack();
    record('consumer_ack', ['group' => $group, 'message_id' => $id]);

    $extra = $channel->basic_get(QUEUE, false);
    record('queue_follow_up', ['group' => $group, 'message_id' => $extra?->get('message_id')]);
    if ($extra !== null) {
        throw new RuntimeException("Group $group delivered an extra message.");
    }
}

function runExperiment(AMQPStreamConnection $connection, AMQPChannel $receiver): void
{
    $cases = [
        ['A', 'unroutable-001', UNBOUND_KEY, false, ['ack'], null],
        ['B', 'unroutable-001', UNBOUND_KEY, true, ['return', 'ack'], null],
        ['C', 'routable-001', BOUND_KEY, true, ['ack'], 'routable-001'],
    ];
    $sequence = 0;
    foreach ($cases as [$group, $id, $key, $mandatory, $expectedCallbacks, $expectedDelivery]) {
        // 每组独立发布通道，回调只对应这次发布，即使 A、B 使用同一 ID。
        $publisher = $connection->channel();
        [$callbacks, $reports] = publishCase($publisher, $group, $id, $key, $mandatory, $sequence);
        $publisher->close();
        verifyDelivery($receiver, $group, $expectedDelivery);

        if ($callbacks !== $expectedCallbacks || array_unique(array_column($reports, 'message_id')) !== [$id]) {
            throw new RuntimeException("Group $group has unexpected publisher callbacks.");
        }
        if ($group === 'B' && (
            $reports[0]['reply_code'] !== 312 || $reports[0]['reply_text'] !== 'NO_ROUTE'
            || $reports[0]['exchange'] !== EXCHANGE || $reports[0]['routing_key'] !== $key
        )) {
            throw new RuntimeException('The returned message does not match the unroutable publication.');
        }
    }
    record('experiment_complete', ['groups' => count($cases), 'publisher_callbacks' => $sequence]);
}

try {
    $command = $argv[1] ?? '';
    if ($command === 'topology') {
        verifyTopology();
        exit(0);
    }

    $connection = connect();
    $channel = $connection->channel();
    switch ($command) {
        case 'probe':
            record('amqp_ready', ['vhost' => VHOST, 'broker_version' => $connection->getServerProperties()['version']]);
            break;
        case 'seed':
            seed($channel);
            break;
        case 'run':
            runExperiment($connection, $channel);
            break;
        case 'reset':
            $channel->queue_delete(QUEUE);
            $channel->exchange_delete(EXCHANGE);
            record('topology_deleted', ['queue' => QUEUE, 'exchange' => EXCHANGE]);
            break;
        default:
            throw new InvalidArgumentException('Expected probe, seed, topology, run or reset.');
    }
    $channel->close();
    $connection->close();
} catch (Throwable $error) {
    fwrite(STDERR, $error::class . ': ' . $error->getMessage() . PHP_EOL);
    exit(1);
}
