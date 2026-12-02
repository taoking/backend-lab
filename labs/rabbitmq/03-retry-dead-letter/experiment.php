<?php

declare(strict_types=1);

use PhpAmqpLib\Channel\AMQPChannel;
use PhpAmqpLib\Connection\AMQPStreamConnection;
use PhpAmqpLib\Exception\AMQPTimeoutException;
use PhpAmqpLib\Message\AMQPMessage;
use PhpAmqpLib\Wire\AMQPTable;

require __DIR__ . '/vendor/autoload.php';

const VHOST = 'dead-letter-retry';
const SOURCE = 'lab03.source';
const DLX = 'lab03.dead';
const DEAD_QUEUE = 'lab03.dlq';
const DEAD_KEY = 'delivery.failed';
const SOURCE_ARGUMENTS = [
    'x-queue-type' => 'quorum',
    'x-delivery-limit' => 3,
    'x-delayed-retry-type' => 'disabled',
    'x-dead-letter-exchange' => DLX,
    'x-dead-letter-routing-key' => DEAD_KEY,
];
const MESSAGE_ID = 'poison-001';
const BODY = 'order-001';
const MAX_REQUEUES = 8;
const SOURCE_WINDOW_SECONDS = 3;
const DEAD_WINDOW_SECONDS = 2;

function connect(): AMQPStreamConnection
{
    return new AMQPStreamConnection(
        '127.0.0.1', 13656, 'lab', 'lab-local-only', VHOST,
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
    $channel->exchange_declare(DLX, 'direct', false, true, false);
    $channel->queue_declare(DEAD_QUEUE, false, true, false, false, false, new AMQPTable(['x-queue-type' => 'classic']));
    $channel->queue_bind(DEAD_QUEUE, DLX, DEAD_KEY);
    $channel->queue_declare(SOURCE, false, true, false, false, false, new AMQPTable(SOURCE_ARGUMENTS));
    record('topology_declared', ['source' => SOURCE, 'exchange' => DLX, 'dead_queue' => DEAD_QUEUE]);
}

function verifyTopology(string $phase, string $queuesJson, string $bindingsJson): void
{
    $queues = array_column(json_decode($queuesJson, true, flags: JSON_THROW_ON_ERROR), null, 'name');
    $bindings = json_decode($bindingsJson, true, flags: JSON_THROW_ON_ERROR);
    $deadBindings = array_values(array_filter(
        $bindings,
        static fn (array $binding): bool => $binding['source_name'] === DLX,
    ));
    record('broker_topology', ['phase' => $phase, 'queues' => $queues, 'dead_bindings' => $deadBindings]);
    if ($deadBindings != [[
        'source_name' => DLX,
        'destination_name' => DEAD_QUEUE,
        'destination_kind' => 'queue',
        'routing_key' => DEAD_KEY,
    ]]) {
        throw new RuntimeException('The DLX must have exactly its intended queue binding.');
    }
    foreach ([SOURCE => 'quorum', DEAD_QUEUE => 'classic'] as $name => $type) {
        $queue = $queues[$name] ?? null;
        if ($queue === null || $queue['type'] !== $type || $queue['durable'] !== true
            || $queue['messages_ready'] !== 0 || $queue['messages_unacknowledged'] !== 0 || $queue['consumers'] !== 0
            || !empty($queue['policy']) || !empty($queue['operator_policy'])) {
            throw new RuntimeException("Queue $name must start empty with its declared type and no consumer or policy.");
        }
    }
    // rabbitmqctl 的每个 AMQP 参数以 [名称, 类型, 值] 返回。
    $arguments = array_column($queues[SOURCE]['arguments'], 2, 0);
    $expectedArguments = SOURCE_ARGUMENTS;
    ksort($arguments);
    ksort($expectedArguments);
    if ($arguments !== $expectedArguments) {
        throw new RuntimeException('The source queue arguments do not match the experiment.');
    }
}

function publish(AMQPChannel $channel, string $group): void
{
    $callbacks = [];
    $capture = static function (string $kind, AMQPMessage $message, array $details = []) use ($group, &$callbacks): void {
        $id = $message->get('message_id');
        $callbacks[] = [$kind, $id];
        record('publisher_callback', ['group' => $group, 'kind' => $kind, 'message_id' => $id] + $details);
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
        'message_id' => MESSAGE_ID, 'delivery_mode' => AMQPMessage::DELIVERY_MODE_PERSISTENT,
    ]);
    record('publish', ['group' => $group, 'message_id' => MESSAGE_ID, 'body' => BODY, 'queue' => SOURCE]);
    $channel->basic_publish($message, '', SOURCE, true);
    $channel->wait_for_pending_acks_returns(5);
    if ($callbacks !== [['ack', MESSAGE_ID]]) {
        throw new RuntimeException("Group $group must receive one publisher ACK for the intended message.");
    }
}

function messageHeaders(AMQPMessage $message): array
{
    return $message->has('application_headers') ? $message->get('application_headers')->getNativeData() : [];
}

function observeSource(AMQPChannel $consumer, string $group): array
{
    $deliveries = 0;
    $consumer->basic_qos(0, 1, false);
    $consumerTag = $consumer->basic_consume(
        SOURCE,
        '',
        false,
        false,
        false,
        false,
        static function (AMQPMessage $message) use ($group, &$deliveries): void {
            $id = $message->has('message_id') ? $message->get('message_id') : null;
            $headers = messageHeaders($message);
            $sequence = ++$deliveries;
            record('source_delivery', [
                'group' => $group, 'sequence' => $sequence, 'message_id' => $id,
                'redelivered' => $message->isRedelivered(),
                'headers' => array_intersect_key($headers, array_flip(['x-delivery-count', 'x-acquired-count'])),
            ]);
            if ($id !== MESSAGE_ID || $message->getBody() !== BODY) {
                throw new RuntimeException("Group $group delivered an unexpected source message.");
            }

            if ($sequence > MAX_REQUEUES) {
                $message->ack();
                $response = ['method' => 'basic.ack', 'purpose' => 'cleanup'];
            } elseif ($group === 'A') {
                $message->nack(requeue: true, multiple: false);
                $response = ['method' => 'basic.nack', 'requeue' => true, 'multiple' => false];
            } else {
                $message->reject(requeue: true);
                $response = ['method' => 'basic.reject', 'requeue' => true];
            }
            record('source_response', ['group' => $group, 'sequence' => $sequence, 'message_id' => $id] + $response);
        },
    );
    record('source_subscription', [
        'group' => $group, 'queue' => SOURCE, 'prefetch' => 1, 'automatic_ack' => false,
        'window_seconds' => SOURCE_WINDOW_SECONDS, 'max_requeues' => MAX_REQUEUES,
    ]);

    $deadline = hrtime(true) + SOURCE_WINDOW_SECONDS * 1_000_000_000;
    while ($deliveries <= MAX_REQUEUES && ($remaining = ($deadline - hrtime(true)) / 1_000_000_000) > 0) {
        try {
            $consumer->wait(null, false, $remaining);
        } catch (AMQPTimeoutException $error) {
            // 只把配额截止时的正常空等记为观测窗口结束。
            if (hrtime(true) < $deadline - 10_000_000) {
                throw $error;
            }
            break;
        }
        if (!$consumer->is_consuming()) {
            throw new RuntimeException("Group $group lost its source subscription.");
        }
    }

    $stop = $deliveries > MAX_REQUEUES ? 'cleanup_ack' : 'observation_window_elapsed';
    record('source_complete', ['group' => $group, 'deliveries' => $deliveries, 'stop' => $stop]);
    return [$consumerTag, $deliveries];
}

function observeDeadQueue(AMQPChannel $channel, string $group): array
{
    $deadline = hrtime(true) + DEAD_WINDOW_SECONDS * 1_000_000_000;
    $total = 0;
    $matched = 0;
    $emptyPolls = 0;
    do {
        $message = $channel->basic_get(DEAD_QUEUE, false);
        if ($message === null) {
            ++$emptyPolls;
            usleep(100_000);
            continue;
        }

        $id = $message->has('message_id') ? $message->get('message_id') : null;
        $death = messageHeaders($message)['x-death'] ?? null;
        $matchesOriginal = $id === MESSAGE_ID && $message->getBody() === BODY;
        $matched += (int) $matchesOriginal;
        record('dead_queue_delivery', [
            'group' => $group, 'queue' => DEAD_QUEUE, 'sequence' => ++$total, 'message_id' => $id,
            'body' => $message->getBody(), 'matches_original' => $matchesOriginal, 'x-death' => $death,
        ]);
        $message->ack();
        record('dead_queue_ack', ['group' => $group, 'sequence' => $total, 'message_id' => $id]);
    } while (hrtime(true) < $deadline);

    record('dead_queue_complete', [
        'group' => $group, 'window_seconds' => DEAD_WINDOW_SECONDS, 'stop' => 'observation_window_elapsed',
        'total' => $total, 'matched' => $matched, 'extra' => $total - min($matched, 1), 'empty_polls' => $emptyPolls,
    ]);
    return [$total, $matched];
}

function run(AMQPStreamConnection $connection, AMQPChannel $publisher, string $group): void
{
    if ($group !== 'A' && $group !== 'B') {
        throw new InvalidArgumentException('Expected group A or B.');
    }
    publish($publisher, $group);
    $consumer = $connection->channel();
    [$consumerTag, $deliveries] = observeSource($consumer, $group);
    $deadChannel = $connection->channel();
    // 先观察死信，再取消仍然打开的源订阅，以免关闭通道影响失败计数。
    [$deadTotal, $deadMatched] = observeDeadQueue($deadChannel, $group);
    if ($deliveries === 0 || ($deliveries <= MAX_REQUEUES && $deadMatched === 0)) {
        throw new RuntimeException("Group $group cannot account for the source message within the observation windows.");
    }
    $consumer->basic_cancel($consumerTag);
    $consumer->close();
    $deadChannel->close();
    record('experiment_complete', ['group' => $group, 'source_deliveries' => $deliveries, 'dead_deliveries' => $deadTotal]);
}

try {
    $command = $argv[1] ?? '';
    if ($command === 'verify') {
        verifyTopology($argv[2], $argv[3], $argv[4]);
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
            run($connection, $channel, $argv[2] ?? '');
            break;
        case 'reset':
            $channel->queue_delete(SOURCE);
            $channel->queue_delete(DEAD_QUEUE);
            $channel->exchange_delete(DLX);
            record('topology_deleted', ['source' => SOURCE, 'exchange' => DLX, 'dead_queue' => DEAD_QUEUE]);
            break;
        default:
            throw new InvalidArgumentException('Expected probe, seed, run, reset or verify.');
    }
    $channel->close();
    $connection->close();
} catch (Throwable $error) {
    fwrite(STDERR, $error::class . ': ' . $error->getMessage() . PHP_EOL);
    exit(1);
}
