<?php

declare(strict_types=1);

use Composer\InstalledVersions;
use PhpAmqpLib\Channel\AMQPChannel;
use PhpAmqpLib\Connection\AMQPStreamConnection;
use PhpAmqpLib\Message\AMQPMessage;
use PhpAmqpLib\Wire\AMQPTable;

require __DIR__ . '/vendor/autoload.php';

const QUEUE = 'order-created';
const AMOUNT_CENTS = 100;

function record(string $event, array $fields = []): void
{
    echo json_encode(['event' => $event, 'at' => (new DateTimeImmutable())->format('Y-m-d\TH:i:s.uP'),
        'pid' => getmypid()] + $fields, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES), PHP_EOL;
    fflush(STDOUT);
}

function verify(bool $condition, string $message): void
{
    if (!$condition) {
        throw new RuntimeException($message);
    }
}

function input(string $group): array
{
    return ['event_id' => "event-$group", 'order_id' => "order-$group", 'amount_cents' => AMOUNT_CENTS];
}

function database(): PDO
{
    return new PDO('mysql:host=mysql;dbname=outbox_lab;charset=utf8mb4', 'outbox', 'outbox-local', [
        PDO::ATTR_TIMEOUT => 2,
        PDO::ATTR_EMULATE_PREPARES => false,
    ]);
}

function broker(): AMQPStreamConnection
{
    return new AMQPStreamConnection(
        'rabbitmq', 5672, 'outbox', 'outbox-local', 'outbox-lab',
        connection_timeout: 2.0, read_write_timeout: 8.0, channel_rpc_timeout: 5.0,
    );
}

function execute(PDO $db, string $sql, array $values = []): PDOStatement
{
    $query = $db->prepare($sql);
    $query->execute($values);
    return $query;
}

function publish(AMQPChannel $channel, string $queue, array $payload): void
{
    $callbacks = [];
    $capture = static function (string $kind, AMQPMessage $message, array $details = []) use (&$callbacks): void {
        $id = $message->get('message_id');
        $callbacks[] = [$kind, $id];
        record('publisher_callback', ['kind' => $kind, 'event_id' => $id] + $details);
    };
    $channel->set_ack_handler(static fn (AMQPMessage $message) => $capture('ack', $message));
    $channel->set_nack_handler(static fn (AMQPMessage $message) => $capture('nack', $message));
    $channel->set_return_listener(
        static fn (int $code, string $reason, string $exchange, string $key, AMQPMessage $message) =>
            $capture('return', $message, ['reply_code' => $code, 'reply_text' => $reason, 'routing_key' => $key]),
    );
    $channel->confirm_select();
    record('publish_attempt', $payload + ['queue' => $queue, 'mandatory' => true, 'persistent' => true]);
    $channel->basic_publish(new AMQPMessage(json_encode($payload, JSON_THROW_ON_ERROR), [
        'message_id' => $payload['event_id'], 'delivery_mode' => AMQPMessage::DELIVERY_MODE_PERSISTENT,
    ]), '', $queue, true);
    $channel->wait_for_pending_acks_returns(5);
    verify($callbacks === [['ack', $payload['event_id']]], 'Expected ACK and no Return.');
}

function dependencyCheck(): void
{
    foreach ([AMQPChannel::class, AMQPStreamConnection::class, AMQPMessage::class, AMQPTable::class] as $class) {
        verify(class_exists($class), "Missing PHP class $class.");
    }
    verify(PHP_SAPI === 'cli' && in_array('mysql', PDO::getAvailableDrivers(), true), 'PHP CLI/PDO MySQL missing.');
    $amqp = InstalledVersions::getPrettyVersion('php-amqplib/php-amqplib');
    verify($amqp === 'v3.7.5' || $amqp === '3.7.5', 'Unexpected php-amqplib version.');
    record('runtime', ['php' => PHP_VERSION, 'sapi' => PHP_SAPI, 'pdo_drivers' => PDO::getAvailableDrivers(),
        'php_amqplib' => $amqp]);
}

function probe(): void
{
    dependencyCheck();
    $db = database();
    $mysql = $db->query('SELECT VERSION() AS version, @@server_uuid AS server_uuid, 1 AS reachable')
        ->fetch(PDO::FETCH_ASSOC);
    $connection = broker();
    $channel = $connection->channel();
    // An exclusive queue verifies the real publishing path before main fixtures exist.
    [$queue] = $channel->queue_declare('', false, false, true, true);
    publish($channel, $queue, input('probe'));
    $message = $channel->basic_get($queue);
    verify($message !== null && $message->get('message_id') === 'event-probe', 'AMQP probe delivery missing.');
    $message->ack();
    $connection->close();
    record('ready', ['mysql' => $mysql, 'vhost' => 'outbox-lab', 'probe_consumer_ack' => true]);
}

function notifyParent(string $phase, array $payload, array $outcome = []): void
{
    $pipe = fopen('php://fd/3', 'w');
    fwrite($pipe, json_encode(['phase' => $phase, 'pid' => getmypid(),
        'event_id' => $payload['event_id']] + $outcome, JSON_THROW_ON_ERROR) . PHP_EOL);
    fclose($pipe);
}

function pauseForSignal(string $phase, array $payload): void
{
    notifyParent($phase, $payload);
    // The parent keeps stdin open and sends SIGKILL while this worker waits here.
    verify(fgets(STDIN) === "continue\n", "Worker left $phase without its control signal.");
}

function produce(array $payload, bool $withOutbox, bool $rollback): void
{
    $db = database();
    $connectionId = $db->query('SELECT CONNECTION_ID()')->fetchColumn();
    $db->beginTransaction();
    $order = execute($db, 'INSERT INTO orders (order_id, amount_cents) VALUES (?, ?)',
        [$payload['order_id'], $payload['amount_cents']]);
    $outboxRows = 0;
    if ($withOutbox) {
        $outboxRows = execute($db, 'INSERT INTO outbox (event_id, order_id, amount_cents) VALUES (?, ?, ?)',
            array_values($payload))->rowCount();
    }
    if ($rollback) {
        record('producer_inserts', $payload + ['connection_id' => $connectionId,
            'order_rows' => $order->rowCount(), 'outbox_rows' => $outboxRows]);
        $db->rollBack();
        record('producer_rollback', $payload + ['connection_id' => $connectionId]);
        notifyParent('completed', $payload);
        return;
    }

    $db->commit();
    record('producer_commit', $payload + ['connection_id' => $connectionId, 'outbox_rows' => $outboxRows]);
    pauseForSignal('after_producer_commit', $payload);
    if (!$withOutbox) {
        $connection = broker();
        publish($connection->channel(), QUEUE, $payload);
        $connection->close();
    }
}

function relay(array $fixture, bool $crash): void
{
    $db = database();
    $payload = execute($db, 'SELECT event_id, order_id, amount_cents FROM outbox
        WHERE event_id = ? AND sent_at IS NULL', [$fixture['event_id']])->fetch(PDO::FETCH_ASSOC);
    $connectionId = $db->query('SELECT CONNECTION_ID()')->fetchColumn();
    record('relay_select', ['event_id' => $fixture['event_id'], 'connection_id' => $connectionId,
        'pending_row' => $payload === false ? null : $payload]);
    if ($payload === false) {
        notifyParent('completed', $fixture, ['publisher_acks' => 0]);
        return;
    }

    $connection = broker();
    publish($connection->channel(), QUEUE, $payload);
    if ($crash) {
        pauseForSignal('after_publisher_confirm', $payload);
    }
    // This autocommit update can only happen after confirming the publish.
    $updated = execute($db, 'UPDATE outbox SET sent_at = UTC_TIMESTAMP(6)
        WHERE event_id = ? AND sent_at IS NULL', [$payload['event_id']])->rowCount();
    verify($updated === 1, 'Expected one pending row to be marked sent.');
    record('relay_mark_sent', $payload + ['connection_id' => $connectionId, 'changed_rows' => $updated]);
    $connection->close();
    notifyParent('completed', $payload, ['publisher_acks' => 1]);
}

function applyEffect(PDO $db, array $payload): string
{
    $db->beginTransaction();
    try {
        // Only a duplicate of the event claim is the expected conflict.
        try {
            execute($db, 'INSERT INTO processed_events (event_id) VALUES (?)', [$payload['event_id']]);
        } catch (PDOException $error) {
            if ($error->getCode() !== '23000' || (int) $error->errorInfo[1] !== 1062) {
                throw $error;
            }
            $db->rollBack();
            record('consumer_duplicate_rollback', $payload + ['sqlstate' => '23000', 'mysql_errno' => 1062]);
            return 'duplicate';
        }
        execute($db, 'INSERT INTO ledger (event_id, order_id, amount_cents) VALUES (?, ?, ?)', array_values($payload));
        $db->commit();
        record('consumer_commit', $payload);
        return 'committed';
    } catch (Throwable $error) {
        if ($db->inTransaction()) {
            $db->rollBack();
        }
        throw $error;
    }
}

function consume(array $fixture): void
{
    $db = database();
    $connection = broker();
    $channel = $connection->channel();
    $counts = ['deliveries' => 0, 'consumer_acks' => 0, 'duplicates' => 0];
    while (($message = $channel->basic_get(QUEUE)) !== null) {
        $payload = json_decode($message->getBody(), true, flags: JSON_THROW_ON_ERROR);
        verify($payload === $fixture && $message->get('message_id') === $fixture['event_id'],
            'Delivery did not match the event ID and payload.');
        $delivery = ['delivery_tag' => $message->getDeliveryTag(), 'redelivered' => $message->isRedelivered()];
        record('consumer_delivery', $payload + $delivery);
        $counts['deliveries']++;
        $outcome = applyEffect($db, $payload);
        $counts['duplicates'] += (int) ($outcome === 'duplicate');
        $message->ack();
        $counts['consumer_acks']++;
        record('consumer_ack', $payload + $delivery + ['outcome' => $outcome]);
    }
    $connection->close();
    notifyParent('completed', $fixture, $counts);
}

function worker(string $role, string $group, string $phase = 'completed'): array
{
    $payload = input($group);
    $process = proc_open([PHP_BINARY, __FILE__, $role, $group],
        [0 => ['pipe', 'r'], 1 => STDOUT, 2 => STDERR, 3 => ['pipe', 'w']], $pipes);
    verify(is_resource($process), "Cannot start $role.");
    try {
        $pid = proc_get_status($process)['pid'];
        $read = [$pipes[3]];
        $write = $except = null;
        verify(stream_select($read, $write, $except, 15) === 1 && ($line = fgets($pipes[3])) !== false,
            "Worker $role/$pid did not report $phase.");
        $result = json_decode($line, true, flags: JSON_THROW_ON_ERROR);
        verify($result['phase'] === $phase && $result['pid'] === $pid && $result['event_id'] === $payload['event_id'],
            "Unexpected worker notification from $role/$pid.");
        $signal = $phase === 'completed' ? null : 9;
        if ($signal !== null) {
            verify(proc_get_status($process)['running'] && proc_terminate($process, $signal),
                "Could not signal live worker $role/$pid.");
        }

        $deadline = hrtime(true) + 3_000_000_000;
        do {
            $status = proc_get_status($process);
            if (!$status['running']) {
                break;
            }
            usleep(10_000);
        } while (hrtime(true) < $deadline);
        record('worker_exit', ['role' => $role, 'worker_pid' => $pid, 'event_id' => $payload['event_id'],
            'phase' => $phase, 'signal_sent' => $signal, 'running' => $status['running'],
            'signaled' => $status['signaled'], 'termination_signal' => $status['termsig'],
            'exit_code' => $status['exitcode']]);
        verify(!$status['running'] && ($signal === null
            ? $status['exitcode'] === 0
            : $status['signaled'] && $status['termsig'] === $signal), "Unexpected worker exit for $role/$pid.");
        return $result;
    } finally {
        if (proc_get_status($process)['running']) {
            proc_terminate($process, 9);
        }
        fclose($pipes[0]);
        fclose($pipes[3]);
        proc_close($process);
    }
}

function observe(string $group, string $phase, array $expected, int $ready): array
{
    $payload = input($group);
    // New connections read externally visible state after the worker has exited.
    $db = database();
    $orders = execute($db, 'SELECT order_id, amount_cents FROM orders WHERE order_id = ?',
        [$payload['order_id']])->fetchAll(PDO::FETCH_ASSOC);
    $outbox = execute($db, 'SELECT event_id, order_id, amount_cents, sent_at FROM outbox WHERE event_id = ?',
        [$payload['event_id']])->fetchAll(PDO::FETCH_ASSOC);
    $processed = execute($db, 'SELECT event_id FROM processed_events WHERE event_id = ?',
        [$payload['event_id']])->fetchAll(PDO::FETCH_COLUMN);
    $ledger = execute($db, 'SELECT event_id, order_id, amount_cents FROM ledger WHERE event_id = ? ORDER BY id',
        [$payload['event_id']])->fetchAll(PDO::FETCH_ASSOC);
    $sent = isset($outbox[0]['sent_at']) ? 1 : 0;
    $counts = ['orders' => count($orders), 'pending' => count($outbox) - $sent,
        'sent' => $sent, 'processed' => count($processed), 'ledger' => count($ledger)];
    record('observer_sql', ['group' => $group, 'phase' => $phase, 'event_id' => $payload['event_id'],
        'connection_id' => $db->query('SELECT CONNECTION_ID()')->fetchColumn(), 'counts' => $counts,
        'orders' => $orders, 'outbox' => $outbox, 'processed_events' => $processed, 'ledger' => $ledger]);
    verify(array_values($counts) === $expected, "Unexpected committed SQL state for $group/$phase.");
    if ($ledger !== []) {
        verify($ledger === [$payload], "Unexpected ledger payload for $group/$phase.");
    }

    $connection = broker();
    [, $actualReady, $consumers] = $connection->channel()->queue_declare(QUEUE, true);
    $connection->close();
    record('observer_queue', ['group' => $group, 'phase' => $phase, 'event_id' => $payload['event_id'],
        'queue' => QUEUE, 'messages_ready' => $actualReady, 'consumers' => $consumers]);
    verify($actualReady === $ready && $consumers === 0, "Unexpected broker queue state for $group/$phase.");
    return $counts + ['total_cents' => array_sum(array_column($ledger, 'amount_cents'))];
}

function seed(): void
{
    $db = database();
    $counts = $db->query('SELECT (SELECT COUNT(*) FROM orders) AS orders,
        (SELECT COUNT(*) FROM outbox) AS outbox, (SELECT COUNT(*) FROM processed_events) AS processed_events,
        (SELECT COUNT(*) FROM ledger) AS ledger')->fetch(PDO::FETCH_ASSOC);
    $connection = broker();
    [, $ready, $consumers] = $connection->channel()->queue_declare(QUEUE, false, true, false, false, false,
        new AMQPTable(['x-queue-type' => 'classic']));
    $connection->close();
    record('seed', ['rows' => $counts, 'queue' => QUEUE, 'messages_ready' => $ready, 'consumers' => $consumers]);
    verify(array_sum($counts) === 0 && $ready === 0 && $consumers === 0, 'Run reset before seeding this instance.');
}

function resetFixture(): void
{
    $db = database();
    $db->beginTransaction();
    $deleted = [];
    foreach (['ledger', 'processed_events', 'outbox', 'orders'] as $table) {
        $deleted[$table] = $db->exec("DELETE FROM $table");
    }
    $db->commit();
    $connection = broker();
    $removed = $connection->channel()->queue_delete(QUEUE);
    $connection->close();
    record('reset', ['rows_deleted' => $deleted, 'queue' => QUEUE, 'messages_discarded' => $removed]);
}

function run(): void
{
    foreach (['A', 'B', 'C'] as $group) {
        $withOutbox = (int) ($group !== 'A');
        $crashRelay = (int) ($group === 'C');
        observe($group, 'initial', [0, 0, 0, 0, 0], 0);
        worker('producer', $group, 'after_producer_commit');
        observe($group, 'after_producer_exit', [1, $withOutbox, 0, 0, 0], 0);
        if ($crashRelay) {
            worker('first-relay', $group, 'after_publisher_confirm');
            observe($group, 'after_first_relay_exit', [1, 1, 0, 0, 0], 1);
        }

        $relay = worker('relay', $group);
        verify($relay['publisher_acks'] === $withOutbox, "Unexpected publisher ACK count for $group.");
        $published = $relay['publisher_acks'] + $crashRelay;
        observe($group, 'after_recovery', [1, 0, $withOutbox, 0, 0], $published);

        $consumer = worker('consumer', $group);
        verify($consumer['deliveries'] === $published && $consumer['consumer_acks'] === $published
            && $consumer['duplicates'] === $crashRelay, "Unexpected consumer counts for $group.");
        $final = observe($group, 'final', [1, 0, $withOutbox, $withOutbox, $withOutbox], 0);
        record('group_result', ['group' => $group, 'event_id' => $consumer['event_id'],
            'publisher_acks' => $published, 'deliveries' => $consumer['deliveries'],
            'consumer_acks' => $consumer['consumer_acks'], 'duplicates' => $consumer['duplicates'],
            'ledger_rows' => $final['ledger'], 'total_cents' => $final['total_cents']]);
    }

    $group = 'rollback';
    observe($group, 'initial', [0, 0, 0, 0, 0], 0);
    worker('rollback', $group);
    observe($group, 'after_rollback', [0, 0, 0, 0, 0], 0);
    $relay = worker('relay', $group);
    verify($relay['publisher_acks'] === 0, 'Rollback probe unexpectedly published.');
    observe($group, 'after_recovery', [0, 0, 0, 0, 0], 0);
}

$command = $argv[1] ?? '';
$group = $argv[2] ?? '';
try {
    match ($command) {
        'dependencies' => dependencyCheck(),
        'probe' => probe(),
        'seed' => seed(),
        'reset' => resetFixture(),
        'run' => run(),
        'producer' => produce(input($group), $group !== 'A', false),
        'rollback' => produce(input($group), true, true),
        'first-relay', 'relay' => relay(input($group), $command === 'first-relay'),
        'consumer' => consume(input($group)),
        default => throw new RuntimeException('Unknown experiment command.'),
    };
} catch (Throwable $error) {
    fwrite(STDERR, "$command/$group: $error\n");
    exit(1);
}
