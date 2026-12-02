<?php

declare(strict_types=1);

use Composer\InstalledVersions;
use PhpAmqpLib\Channel\AMQPChannel;
use PhpAmqpLib\Connection\AMQPStreamConnection;
use PhpAmqpLib\Exception\AMQPConnectionClosedException;
use PhpAmqpLib\Exception\AMQPProtocolException;
use PhpAmqpLib\Exception\AMQPTimeoutException;
use PhpAmqpLib\Message\AMQPMessage;
use PhpAmqpLib\Wire\AMQPTable;

require __DIR__ . '/vendor/autoload.php';

const VHOST = 'quorum-failover';
const SURVIVOR_PORT = 13656;
const INITIAL_LEADER_PORT = 13657;
const QUEUES = ['lab05_majority', 'lab05_minority'];
const SEED_IDS = ['seed-01', 'seed-02', 'seed-03', 'seed-04', 'seed-05'];
const FAULT_ID = 'during-fault';
const RECOVERY_ID = 'after-recovery';

function logEvent(string $event, array $fields = []): void
{
    echo json_encode(['event' => $event] + $fields, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES), PHP_EOL;
}

function connect(int $port = SURVIVOR_PORT): AMQPStreamConnection
{
    return new AMQPStreamConnection(
        '127.0.0.1',
        $port,
        'lab',
        'lab-local-only',
        VHOST,
        connection_timeout: 2.0,
        read_write_timeout: 10.0,
        channel_rpc_timeout: 10.0,
    );
}

function queueArgs(): AMQPTable
{
    return new AMQPTable([
        'x-queue-type' => 'quorum',
        'x-quorum-initial-group-size' => 3,
        'x-queue-leader-locator' => 'client-local',
    ]);
}

function declareEmptyQueue(AMQPChannel $channel, string $queue): void
{
    [, $ready, $consumers] = $channel->queue_declare($queue, false, true, false, false, false, queueArgs());
    logEvent('declare', ['queue' => $queue, 'type' => 'quorum', 'ready' => $ready, 'consumers' => $consumers]);
    if ($ready !== 0 || $consumers !== 0) {
        throw new RuntimeException("Queue $queue was not empty");
    }
}

function enableConfirms(AMQPChannel $channel, ?string &$confirm, bool &$returned): void
{
    $channel->confirm_select();
    $channel->set_ack_handler(static function (AMQPMessage $message) use (&$confirm): void {
        $confirm = 'ack';
        logEvent('confirm', ['id' => $message->get('message_id'), 'outcome' => $confirm]);
    });
    $channel->set_nack_handler(static function (AMQPMessage $message) use (&$confirm): void {
        $confirm = 'nack';
        logEvent('confirm', ['id' => $message->get('message_id'), 'outcome' => $confirm]);
    });
    $channel->set_return_listener(static function (
        int $code,
        string $text,
        string $exchange,
        string $key,
        AMQPMessage $message
    ) use (&$returned): void {
        $returned = true;
        logEvent('return', ['id' => $message->get('message_id'), 'code' => $code, 'text' => $text]);
    });
}

function publish(AMQPChannel $channel, string $queue, string $id): void
{
    // 默认 direct exchange 把队列名作为路由键。mandatory 便于区分无路由的 ACK。
    $message = new AMQPMessage($id, ['message_id' => $id, 'delivery_mode' => 2]);
    $channel->basic_publish($message, '', $queue, true);
    logEvent('publish_sent', ['queue' => $queue, 'id' => $id, 'mandatory' => true]);
    $channel->wait_for_pending_acks_returns(10.0);
}

function publishConfirmed(AMQPChannel $channel, string $queue, array $ids): void
{
    $confirm = null;
    $returned = false;
    enableConfirms($channel, $confirm, $returned);
    foreach ($ids as $id) {
        $confirm = null;
        $returned = false;
        publish($channel, $queue, $id);
        if ($confirm !== 'ack' || $returned) {
            throw new RuntimeException("Message $id lacks a routed publisher ACK");
        }
    }
}

function getAndAck(AMQPChannel $channel, string $queue, string $phase): ?string
{
    logEvent('get_requested', ['phase' => $phase, 'queue' => $queue]);
    $message = $channel->basic_get($queue, false);
    if ($message === null) {
        logEvent('get_empty', ['phase' => $phase]);
        return null;
    }

    $id = $message->get('message_id');
    logEvent('delivery', ['phase' => $phase, 'id' => $id, 'redelivered' => $message->isRedelivered()]);
    $message->ack();
    logEvent('consumer_ack_sent', ['phase' => $phase, 'id' => $id]);
    return $id;
}

function readiness(): void
{
    $connection = connect();
    $channel = $connection->channel();
    $queue = 'lab05_readiness';
    declareEmptyQueue($channel, $queue);
    publishConfirmed($channel, $queue, ['readiness']);
    if (getAndAck($channel, $queue, 'readiness') !== 'readiness') {
        throw new RuntimeException('Readiness round trip did not return its message');
    }
    $channel->queue_delete($queue);
    $connection->close();
    logEvent('readiness_ok', ['port' => SURVIVOR_PORT, 'php' => PHP_VERSION,
        'php_amqplib' => InstalledVersions::getPrettyVersion('php-amqplib/php-amqplib')]);
}

function seed(string $queue): void
{
    // 仅声明使用 A 的 AMQP 入口。播种与故障、恢复期间的消息操作始终走 C。
    $initialLeader = connect(INITIAL_LEADER_PORT);
    declareEmptyQueue($initialLeader->channel(), $queue);
    $initialLeader->close();
    $survivor = connect();
    publishConfirmed($survivor->channel(), $queue, SEED_IDS);
    $survivor->close();
}

function faultProbe(string $operation, string $queue): void
{
    $start = hrtime(true);
    $phase = 'connect';
    $connection = null;
    try {
        $connection = connect();
        logEvent('handshake_ok', ['operation' => $operation, 'port' => SURVIVOR_PORT]);
        $phase = 'channel';
        $channel = $connection->channel();
        if ($operation === 'publish') {
            $phase = 'confirm_select';
            $confirm = null;
            $returned = false;
            enableConfirms($channel, $confirm, $returned);
            $phase = 'publish';
            publish($channel, $queue, FAULT_ID);
            $result = $returned ? 'return' : ($confirm ?? 'no_confirm');
        } else {
            $phase = 'get';
            $result = getAndAck($channel, $queue, 'fault') === null ? 'empty' : 'delivered';
        }
    } catch (AMQPTimeoutException $exception) {
        $result = 'amqp_timeout';
        $detail = $exception->getMessage();
    } catch (AMQPProtocolException | AMQPConnectionClosedException $exception) {
        $replyCode = $exception->getCode();
        // php-amqplib 也用 AMQPConnectionClosedException 报告断开的 TCP socket。
        $result = $replyCode >= 200 && $replyCode < 600 ? 'broker_protocol_close' : 'connection_closed';
        $detail = $exception->getMessage();
    } catch (RuntimeException $exception) {
        $result = 'connection_or_io_error';
        $detail = $exception->getMessage();
    }

    logEvent('probe_result', ['operation' => $operation, 'phase' => $phase, 'outcome' => $result,
        'elapsed_ms' => round((hrtime(true) - $start) / 1e6, 1), 'reply_code' => $replyCode ?? null,
        'detail' => $detail ?? null]);
    // 即使探针已超时，也先关连接再恢复节点。外部进程期限同时约束可能阻塞的关闭。
    $connection?->close();
}

function eventLines(string $path): array
{
    $events = [];
    foreach (file($path, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES) as $line) {
        $record = json_decode($line, true);
        if (is_array($record)) {
            $events[] = $record;
        }
    }
    return $events;
}

function selectEvents(array $events, string $type): array
{
    return array_values(array_filter($events, static fn (array $event): bool => $event['event'] === $type));
}

function recoverAndCheck(string $queue, string $publishLog, string $readLog): void
{
    $writes = eventLines($publishLog);
    $reads = eventLines($readLog);
    $confirms = selectEvents($writes, 'confirm');
    $routedAck = array_column($confirms, 'outcome') === ['ack'] && selectEvents($writes, 'return') === [];
    $deliveries = array_column(selectEvents($reads, 'delivery'), 'id');
    $seenAck = array_column(selectEvents($reads, 'consumer_ack_sent'), 'id');
    $majority = $queue === QUEUES[0];

    if (selectEvents($writes, 'handshake_ok') === [] || selectEvents($reads, 'handshake_ok') === []
        || count(selectEvents($writes, 'publish_sent')) !== 1 || count(selectEvents($reads, 'get_requested')) !== 1) {
        throw new RuntimeException('Fault probes did not reach the queue path through the surviving AMQP endpoint');
    }
    if ($majority) {
        if (!$routedAck || count($deliveries) !== 1 || $deliveries !== $seenAck || !in_array($seenAck[0], SEED_IDS, true)) {
            throw new RuntimeException('Majority did not confirm the routed fault message and deliver one seed message');
        }
    } elseif (in_array('ack', array_column($confirms, 'outcome'), true) || $deliveries !== [] || selectEvents($writes, 'return') !== []) {
        throw new RuntimeException('Minority observed a positive confirm, a delivery, or an unexpected routing return');
    }

    $connection = connect();
    $channel = $connection->channel();
    // 独立 ID 验证恢复后能写，并为故障探针可能的去向保留区分。
    publishConfirmed($channel, $queue, [RECOVERY_ID]);
    $received = [];
    while (count($received) <= count(SEED_IDS) + 2 && ($id = getAndAck($channel, $queue, 'recovery')) !== null) {
        $received[] = $id;
    }
    $connection->close();

    $expectedSeeds = array_values(array_diff(SEED_IDS, $seenAck));
    $expected = [...$expectedSeeds, RECOVERY_ID];
    $faultIdSeen = in_array(FAULT_ID, $received, true);
    if ($routedAck || $faultIdSeen) {
        $expected[] = FAULT_ID;
    }
    logEvent('group_result', [
        'queue' => $queue, 'confirmed_during_fault' => $routedAck, 'delivered_during_fault' => $deliveries,
        'expected_seed_ids_after_recovery' => $expectedSeeds, 'recovered_ids' => $received,
        'fault_id_seen_after_recovery' => $faultIdSeen, 'recovery_barrier_id' => RECOVERY_ID,
    ]);
    sort($expected);
    sort($received);
    if ($received !== $expected) {
        throw new RuntimeException('Recovered IDs do not match confirmed messages and the separately tracked fault probe');
    }
}

function resetQueues(): void
{
    $connection = connect();
    $channel = $connection->channel();
    foreach (QUEUES as $queue) {
        $channel->queue_delete($queue);
    }
    $connection->close();
    logEvent('queues_deleted', ['queues' => QUEUES]);
}

try {
    $command = $argv[1] ?? '';
    $queue = $argv[2] ?? '';
    if (!in_array($command, ['readiness', 'reset'], true) && !in_array($queue, QUEUES, true)) {
        throw new InvalidArgumentException('Expected a known experiment queue');
    }
    match ($command) {
        'readiness' => readiness(),
        'seed' => seed($queue),
        'fault-publish' => faultProbe('publish', $queue),
        'fault-get' => faultProbe('get', $queue),
        'recover' => recoverAndCheck($queue, $argv[3], $argv[4]),
        'reset' => resetQueues(),
        default => throw new InvalidArgumentException("Unknown operation $command"),
    };
} catch (Throwable $exception) {
    fwrite(STDERR, $exception::class . ': ' . $exception->getMessage() . PHP_EOL);
    exit(1);
}
