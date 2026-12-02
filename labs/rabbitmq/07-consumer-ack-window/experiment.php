<?php

declare(strict_types=1);

use Composer\InstalledVersions;
use PhpAmqpLib\Channel\AMQPChannel;
use PhpAmqpLib\Connection\AMQPStreamConnection;
use PhpAmqpLib\Exception\AMQPTimeoutException;
use PhpAmqpLib\Message\AMQPMessage;
use PhpAmqpLib\Wire\AMQPTable;

require __DIR__ . '/vendor/autoload.php';

const VHOST = 'consumer-ack-window';
const DATABASE = __DIR__ . '/../.lab-data/consumer-ack-window/effects.sqlite';
const QUEUES = ['A' => 'lab07.before-ack', 'B' => 'lab07.after-ack'];
const MESSAGE_ID = 'order-001';
const BODY = 'increment-order-counter';
const REPLACEMENT_SECONDS = 3;

function record(string $event, array $fields = []): void
{
    echo json_encode(['event' => $event] + $fields, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES), PHP_EOL;
    fflush(STDOUT);
}

function connect(): AMQPStreamConnection
{
    return new AMQPStreamConnection(
        '127.0.0.1', 13656, 'lab', 'lab-local-only', VHOST,
        connection_timeout: 2.0, read_write_timeout: 8.0, channel_rpc_timeout: 5.0,
    );
}

function database(): PDO
{
    return new PDO('sqlite:' . DATABASE, options: [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]);
}

function businessCount(PDO $db, string $queue): int
{
    $query = $db->prepare('SELECT count FROM effects WHERE queue = ?');
    $query->execute([$queue]);
    $count = $query->fetchColumn();
    if ($count === false) {
        throw new RuntimeException("No SQLite counter for $queue.");
    }
    return (int) $count;
}

function commitBusinessWrite(string $queue): int
{
    $db = database();
    $db->beginTransaction();
    $update = $db->prepare('UPDATE effects SET count = count + 1 WHERE queue = ?');
    $update->execute([$queue]);
    if ($update->rowCount() !== 1) {
        throw new RuntimeException("Expected one SQLite row to update for $queue.");
    }
    $db->commit();
    return businessCount($db, $queue);
}

function publish(AMQPChannel $channel, string $queue): void
{
    $callbacks = [];
    $capture = static function (string $kind, AMQPMessage $message, array $details = []) use (&$callbacks): void {
        $id = $message->get('message_id');
        $callbacks[] = [$kind, $id];
        record('publisher_callback', ['kind' => $kind, 'message_id' => $id] + $details);
    };
    $channel->set_ack_handler(static fn (AMQPMessage $msg) => $capture('ack', $msg));
    $channel->set_nack_handler(static fn (AMQPMessage $msg) => $capture('nack', $msg));
    $channel->set_return_listener(
        static fn (int $code, string $reason, string $exchange, string $key, AMQPMessage $msg) =>
            $capture('return', $msg, ['reply_code' => $code, 'reply_text' => $reason]),
    );
    $channel->confirm_select();
    record('publish', ['queue' => $queue, 'message_id' => MESSAGE_ID, 'mandatory' => true, 'persistent' => true]);
    $channel->basic_publish(new AMQPMessage(BODY, [
        'message_id' => MESSAGE_ID, 'delivery_mode' => AMQPMessage::DELIVERY_MODE_PERSISTENT,
    ]), '', $queue, true);
    $channel->wait_for_pending_acks_returns(5);
    if ($callbacks !== [['ack', MESSAGE_ID]]) {
        throw new RuntimeException("Expected one positive publisher confirm and no Return for $queue.");
    }
}

function deliveryFields(AMQPMessage $message): array
{
    $id = $message->get('message_id');
    if ($id !== MESSAGE_ID || $message->getBody() !== BODY) {
        throw new RuntimeException('Delivery did not match the published ID and body.');
    }
    return ['message_id' => $id, 'redelivered' => $message->isRedelivered()];
}

/** The first worker stays alive at the ACK boundary while the parent observes the broker. */
function firstConsumer(string $group): void
{
    $queue = QUEUES[$group];
    $connection = connect();
    $channel = $connection->channel();
    $channel->basic_qos(0, 1, false);
    $message = null;
    $channel->basic_consume($queue, '', false, false, false, false,
        static function (AMQPMessage $delivery) use (&$message): void {
            $message = $delivery;
        },
    );
    $channel->wait(null, false, 8);
    if ($message === null) {
        throw new RuntimeException('The first consumer did not receive the message.');
    }

    $delivery = deliveryFields($message);
    record('first_commit', ['group' => $group, 'pid' => getmypid(), 'queue' => $queue] + $delivery + [
        'business_count' => commitBusinessWrite($queue),
    ]);
    if (fgets(STDIN) !== "continue\n") {
        throw new RuntimeException('The parent did not release the pre-ACK barrier.');
    }
    if ($group === 'B') {
        $message->ack();
    }
    record('first_ack_boundary', ['group' => $group, 'pid' => getmypid(), 'ack_sent' => $group === 'B']);
    // The parent sends SIGKILL to this worker while its AMQP connection remains open.
    fgets(STDIN);
    throw new RuntimeException('The first consumer left its barrier without SIGKILL.');
}

function replacementConsumer(string $group): void
{
    $queue = QUEUES[$group];
    $connection = connect();
    $channel = $connection->channel();
    $channel->basic_qos(0, 1, false);
    $deliveries = [];
    $tag = $channel->basic_consume(
        $queue, '', false, false, false, false,
        static function (AMQPMessage $message) use ($queue, &$deliveries): void {
            $delivery = deliveryFields($message) + ['business_count' => commitBusinessWrite($queue)];
            $message->ack();
            $deliveries[] = $delivery + ['ack_sent' => true];
        },
    );
    $deadline = hrtime(true) + REPLACEMENT_SECONDS * 1_000_000_000;
    while (($remaining = ($deadline - hrtime(true)) / 1_000_000_000) > 0) {
        try {
            $channel->wait(null, false, $remaining);
        } catch (AMQPTimeoutException) {
            break;
        }
    }
    $channel->basic_cancel($tag);
    $connection->close();
    record('replacement_observation', [
        'group' => $group, 'pid' => getmypid(), 'queue' => $queue,
        'window_seconds' => REPLACEMENT_SECONDS, 'deliveries' => $deliveries,
    ]);
}

function queueStats(string $queue): array
{
    $process = proc_open([
        'docker', 'compose', '-f', '../_env/compose.yaml', '-f', 'compose.override.yaml',
        '-p', 'lab-rabbitmq', 'exec', '-T', 'rabbitmq', 'rabbitmqctl', '-q', '--formatter', 'json',
        'list_queues', '-p', VHOST, 'name', 'type', 'durable', 'messages_ready',
        'messages_unacknowledged', 'consumers', '--timeout', '4',
    ], [['file', '/dev/null', 'r'], ['pipe', 'w']], $pipes, __DIR__);
    if ($process === false) {
        throw new RuntimeException('Could not start the broker status command.');
    }
    $output = stream_get_contents($pipes[1]);
    fclose($pipes[1]);
    if (proc_close($process) !== 0) {
        throw new RuntimeException("Could not read broker queue status: $output");
    }
    $queues = array_column(json_decode($output, true, flags: JSON_THROW_ON_ERROR), null, 'name');
    $stats = $queues[$queue] ?? null;
    if ($stats === null || $stats['type'] !== 'quorum' || $stats['durable'] !== true) {
        throw new RuntimeException("Expected a durable Quorum queue $queue.");
    }
    return $stats;
}

function waitQueue(string $group, string $phase, int $ready, int $unacked, int $consumers): void
{
    $deadline = hrtime(true) + 8_000_000_000;
    do {
        $stats = queueStats(QUEUES[$group]);
        record('broker_queue', ['group' => $group, 'phase' => $phase] + $stats);
        if ([$stats['messages_ready'], $stats['messages_unacknowledged'], $stats['consumers']]
            === [$ready, $unacked, $consumers]) {
            return;
        }
        usleep(100_000);
    } while (hrtime(true) < $deadline);
    throw new RuntimeException("Queue $group did not reach $ready/$unacked with $consumers consumers in $phase.");
}

function startWorker(string $role, string $group, array &$pipes)
{
    $worker = proc_open([PHP_BINARY, __FILE__, $role, $group], [['pipe', 'r'], ['pipe', 'w']], $pipes);
    if ($worker === false) {
        throw new RuntimeException("Could not start PHP worker $role.");
    }
    return $worker;
}

function workerEvent($pipe, string $event, string $group, int $pid): array
{
    $read = [$pipe];
    $write = $except = null;
    if (stream_select($read, $write, $except, 10) !== 1 || ($line = fgets($pipe)) === false) {
        throw new RuntimeException("Worker $pid did not report $event.");
    }
    $result = json_decode($line, true, flags: JSON_THROW_ON_ERROR);
    echo $line;
    if ($result['event'] !== $event || $result['group'] !== $group || $result['pid'] !== $pid) {
        throw new RuntimeException("Unexpected event from worker $pid.");
    }
    return $result;
}

function workerExit($worker): array
{
    $deadline = hrtime(true) + 3_000_000_000;
    do {
        $status = proc_get_status($worker);
        if (!$status['running']) {
            return $status;
        }
        usleep(10_000);
    } while (hrtime(true) < $deadline);
    throw new RuntimeException('PHP worker did not exit before the deadline.');
}

function closeWorker($worker, array $pipes): void
{
    if (proc_get_status($worker)['running']) {
        proc_terminate($worker, 9);
    }
    foreach ($pipes as $pipe) {
        fclose($pipe);
    }
    proc_close($worker);
}

function runGroup(string $group): void
{
    $queue = QUEUES[$group];
    waitQueue($group, 'initial', 0, 0, 0);
    if (businessCount(database(), $queue) !== 0) {
        throw new RuntimeException("Expected an unused SQLite counter for group $group.");
    }
    $connection = connect();
    publish($connection->channel(), $queue);
    $connection->close();
    waitQueue($group, 'published', 1, 0, 0);

    $pipes = [];
    $worker = startWorker('first', $group, $pipes);
    try {
        $pid = proc_get_status($worker)['pid'];
        $first = workerEvent($pipes[1], 'first_commit', $group, $pid);
        $count = businessCount(database(), $queue);
        record('parent_commit_check', ['group' => $group, 'queue' => $queue, 'business_count' => $count]);
        if ($count !== 1 || $first['business_count'] !== 1 || $first['redelivered'] !== false) {
            throw new RuntimeException("Invalid initial delivery or committed business write for group $group.");
        }

        // Both groups first establish an actual Unacked=1. Only B then sends an ACK.
        waitQueue($group, 'before_ack', 0, 1, 1);
        fwrite($pipes[0], "continue\n");
        $boundary = workerEvent($pipes[1], 'first_ack_boundary', $group, $pid);
        if ($boundary['ack_sent'] !== ($group === 'B')) {
            throw new RuntimeException("Unexpected ACK boundary for group $group.");
        }
        waitQueue($group, 'before_kill', 0, $group === 'A' ? 1 : 0, 1);
        if (!proc_get_status($worker)['running'] || !proc_terminate($worker, 9)) {
            throw new RuntimeException("Could not signal the live worker $pid.");
        }
        $exit = workerExit($worker);
        record('worker_terminated', [
            'group' => $group, 'pid' => $pid, 'signal_sent' => 9, 'signaled' => $exit['signaled'],
            'termination_signal' => $exit['termsig'], 'running' => $exit['running'],
        ]);
        if (!$exit['signaled'] || $exit['termsig'] !== 9) {
            throw new RuntimeException("Worker $pid did not terminate by SIGKILL.");
        }
    } finally {
        closeWorker($worker, $pipes);
    }

    $replacement = startWorker('replacement', $group, $pipes);
    try {
        $replacementPid = proc_get_status($replacement)['pid'];
        $result = workerEvent($pipes[1], 'replacement_observation', $group, $replacementPid);
        if (workerExit($replacement)['exitcode'] !== 0) {
            throw new RuntimeException("Replacement $replacementPid failed.");
        }
    } finally {
        closeWorker($replacement, $pipes);
    }
    waitQueue($group, 'final', 0, 0, 0);
    $count = businessCount(database(), $queue);
    record('group_result', [
        'group' => $group, 'queue' => $queue, 'first_worker_pid' => $pid,
        'replacement_pid' => $replacementPid, 'replacement_deliveries' => count($result['deliveries']),
        'business_count_final' => $count,
    ]);
    if ($count !== 1 + count($result['deliveries'])) {
        throw new RuntimeException("SQLite and AMQP observation disagree for group $group.");
    }
}

function seed(): void
{
    if (file_exists(DATABASE)) {
        throw new RuntimeException('An experiment SQLite database already exists. Run reset first.');
    }
    $connection = connect();
    $channel = $connection->channel();
    $db = database();
    $db->exec('CREATE TABLE effects (queue TEXT PRIMARY KEY, count INTEGER NOT NULL)');
    $insert = $db->prepare('INSERT INTO effects (queue, count) VALUES (?, 0)');
    foreach (QUEUES as $group => $queue) {
        $channel->queue_declare($queue, false, true, false, false, false, new AMQPTable(['x-queue-type' => 'quorum']));
        $insert->execute([$queue]);
        waitQueue($group, 'seed', 0, 0, 0);
        record('sqlite_seeded', ['group' => $group, 'queue' => $queue, 'business_count' => businessCount($db, $queue)]);
    }
    $connection->close();
}

function resetExperiment(): void
{
    $connection = connect();
    $channel = $connection->channel();
    foreach (QUEUES as $queue) {
        $channel->queue_delete($queue);
    }
    $connection->close();
    if (file_exists(DATABASE) && !unlink(DATABASE)) {
        throw new RuntimeException('Could not remove the experiment counter database.');
    }
    record('reset', ['queues_deleted' => array_values(QUEUES), 'sqlite_removed' => !file_exists(DATABASE)]);
}

function probe(): void
{
    $connection = connect();
    $channel = $connection->channel();
    [$queue] = $channel->queue_declare('', false, false, true, true);
    publish($channel, $queue);
    $message = $channel->basic_get($queue, false);
    if ($message === null) {
        throw new RuntimeException('The AMQP readiness probe received no delivery.');
    }
    $delivery = deliveryFields($message);
    $message->ack();
    record('amqp_ready', $delivery + [
        'vhost' => VHOST, 'broker_version' => $connection->getServerProperties()['version'],
        'php_version' => PHP_VERSION, 'php_amqplib' => InstalledVersions::getPrettyVersion('php-amqplib/php-amqplib'),
        'sqlite_version' => (new PDO('sqlite::memory:'))->query('SELECT sqlite_version()')->fetchColumn(),
    ]);
    $connection->close();
}

try {
    $command = $argv[1] ?? '';
    $group = $argv[2] ?? '';
    if (in_array($command, ['run', 'first', 'replacement'], true) && !isset(QUEUES[$group])) {
        throw new InvalidArgumentException('Expected group A or B.');
    }
    match ($command) {
        'probe' => probe(),
        'seed' => seed(),
        'run' => runGroup($group),
        'reset' => resetExperiment(),
        'first' => firstConsumer($group),
        'replacement' => replacementConsumer($group),
        default => throw new InvalidArgumentException("Unknown command $command."),
    };
} catch (Throwable $error) {
    fwrite(STDERR, $error::class . ': ' . $error->getMessage() . PHP_EOL);
    exit(1);
}
