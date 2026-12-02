<?php

declare(strict_types=1);

use PhpAmqpLib\Connection\AMQPStreamConnection;
use PhpAmqpLib\Exception\AMQPTimeoutException;
use PhpAmqpLib\Message\AMQPMessage;
use PhpAmqpLib\Wire\AMQPTable;

require __DIR__ . '/vendor/autoload.php';

const QUEUE_TYPES = ['classic', 'quorum', 'stream'];
const MESSAGE_COUNT = 100;
const PREFETCH = 20;
const SECOND_READ_SECONDS = 5;

function connect(): AMQPStreamConnection
{
    return new AMQPStreamConnection(
        '127.0.0.1',
        13656,
        'lab',
        'lab-local-only',
        'queue-types',
        connection_timeout: 2.0,
        read_write_timeout: 12.0,
        channel_rpc_timeout: 5.0,
    );
}

function messageIds(): array
{
    return array_map(static fn (int $id): string => sprintf('%03d', $id), range(1, MESSAGE_COUNT));
}

function report(string $event, array $fields = []): void
{
    echo json_encode(['event' => $event] + $fields, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES), PHP_EOL;
}

function seed(): void
{
    $connection = connect();
    $channel = $connection->channel();
    $channel->confirm_select();

    $confirmed = $nacked = $returned = [];
    $channel->set_ack_handler(static function (AMQPMessage $message) use (&$confirmed): void {
        $confirmed[] = $message->get('message_id');
    });
    $channel->set_nack_handler(static function (AMQPMessage $message) use (&$nacked): void {
        $nacked[] = $message->get('message_id');
    });
    $channel->set_return_listener(
        static function (int $code, string $reason, string $exchange, string $routingKey, AMQPMessage $message)
        use (&$returned): void {
            $returned[] = ['id' => $message->get('message_id'), 'queue' => $routingKey, 'code' => $code, 'reason' => $reason];
        },
    );

    foreach (QUEUE_TYPES as $type) {
        $confirmed = $nacked = $returned = [];
        $channel->queue_declare($type, false, true, false, false, false, new AMQPTable(['x-queue-type' => $type]));
        foreach (messageIds() as $id) {
            $message = new AMQPMessage($id, [
                'message_id' => $id,
                'delivery_mode' => AMQPMessage::DELIVERY_MODE_PERSISTENT,
            ]);
            $channel->basic_publish($message, '', $type, true);
        }
        $channel->wait_for_pending_acks_returns(10);
        sort($confirmed, SORT_STRING);
        report('published', [
            'queue' => $type,
            'count' => MESSAGE_COUNT,
            'confirm_count' => count($confirmed),
            'confirmed_ids' => $confirmed,
            'nacked_ids' => $nacked,
            'returned' => $returned,
        ]);
        if ($confirmed !== messageIds() || $nacked !== [] || $returned !== []) {
            throw new RuntimeException("Incomplete or unroutable publish to $type");
        }
    }
    $channel->close();
    $connection->close();
}

function consume(string $type, string $subscriber): void
{
    // 每次调用建立一条新连接，A 的关闭完成之后才会执行 B。
    $connection = connect();
    $channel = $connection->channel();
    $channel->basic_qos(0, PREFETCH, false);
    $arguments = new AMQPTable($type === 'stream' ? ['x-stream-offset' => 'first'] : []);
    $ids = $redelivered = $payloadMismatches = [];
    $acks = 0;
    $receive = static function (AMQPMessage $message) use (&$ids, &$redelivered, &$payloadMismatches, &$acks): void {
        $id = $message->get('message_id');
        $ids[] = $id;
        if ($message->isRedelivered()) {
            $redelivered[] = $id;
        }
        if ($message->getBody() !== $id) {
            $payloadMismatches[] = $id;
        }
        $message->ack();
        ++$acks;
    };
    $tag = $channel->basic_consume($type, "$type-$subscriber", false, false, false, false, $receive, null, $arguments);
    report('subscribed', [
        'queue' => $type, 'subscriber' => $subscriber, 'pid' => getmypid(), 'tag' => $tag,
        'prefetch' => PREFETCH, 'arguments' => $arguments->getNativeData(),
    ]);

    $window = $subscriber === 'A' ? 10 : SECOND_READ_SECONDS;
    $started = hrtime(true) / 1e9;
    $stop = 'window_elapsed';
    while (($remaining = $started + $window - hrtime(true) / 1e9) > 0) {
        // B 即使收满 100 条也等到窗口结束，以捕捉额外交付。
        if ($subscriber === 'A' && count($ids) >= MESSAGE_COUNT) {
            $stop = 'batch_received';
            break;
        }
        try {
            $channel->wait(null, false, $remaining);
        } catch (AMQPTimeoutException) {
            $stop = 'normal_timeout';
            break;
        }
    }
    $elapsedMs = round((hrtime(true) / 1e9 - $started) * 1000, 2);
    $channel->basic_cancel($tag);
    $channel->close();
    $connection->close();

    report('consumed', [
        'queue' => $type, 'subscriber' => $subscriber, 'count' => count($ids), 'ack_count' => $acks, 'ids' => $ids,
        'redelivered_ids' => $redelivered, 'payload_mismatches' => $payloadMismatches,
        'window_seconds' => $window, 'elapsed_ms' => $elapsedMs, 'stop' => $stop,
        'channel_closed' => true, 'connection_closed' => true,
    ]);
    $expectedIds = ($subscriber === 'A' || $type === 'stream') ? messageIds() : [];
    sort($ids, SORT_STRING);
    if ($ids !== $expectedIds || $payloadMismatches !== []) {
        throw new RuntimeException("Unexpected deliveries for $type subscriber $subscriber");
    }
}

function checkBroker(string $type, ?int $sample): bool
{
    $queues = json_decode(stream_get_contents(STDIN), true, flags: JSON_THROW_ON_ERROR);
    if ($type === '') {
        report('broker_vhost', ['queues' => $queues]);
        if ($queues !== []) {
            throw new RuntimeException('Queue state already exists. Use reset before seed.');
        }
        return true;
    }

    foreach ($queues as $queue) {
        if ($queue['name'] === $type) {
            if ($queue['type'] !== $type
                || !is_int($queue['messages_ready'] ?? null)
                || !is_int($queue['messages_unacknowledged'] ?? null)
            ) {
                throw new RuntimeException("Unexpected broker response for $type");
            }
            report('broker_after_ack', ['sample' => $sample] + $queue);
            return $queue['messages_ready'] === 0 && $queue['messages_unacknowledged'] === 0;
        }
    }
    throw new RuntimeException("Queue $type was not reported by the broker");
}

function resetExperiment(): void
{
    $connection = connect();
    $channel = $connection->channel();
    foreach (QUEUE_TYPES as $type) {
        $channel->queue_delete($type);
    }
    $channel->close();
    $connection->close();
}

try {
    switch ($argv[1] ?? '') {
        case 'probe':
            $connection = connect();
            $version = $connection->getServerProperties()['version'][1] ?? null;
            $channel = $connection->channel();
            $channel->basic_qos(0, PREFETCH, false);
            $channel->close();
            $connection->close();
            report('amqp_ready', ['broker' => $version, 'vhost' => 'queue-types']);
            break;
        case 'seed':
            seed();
            break;
        case 'consume':
            consume($argv[2], $argv[3]);
            break;
        case 'broker':
            if (!checkBroker($argv[2] ?? '', isset($argv[3]) ? (int) $argv[3] : null)) {
                exit(3);
            }
            break;
        case 'reset':
            resetExperiment();
            break;
        default:
            throw new InvalidArgumentException('Missing experiment operation');
    }
} catch (Throwable $error) {
    fwrite(STDERR, get_class($error) . ': ' . $error->getMessage() . PHP_EOL);
    exit(1);
}
