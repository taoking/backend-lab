<?php

declare(strict_types=1);

require __DIR__ . '/resp.php';

// This fixture forwards just the replica's TCP stream. Killing it closes both
// sockets, while Sentinel and the PHP writer keep their direct connections.
function forward($replica, string $primaryIp): void
{
    $primary = @stream_socket_client("tcp://$primaryIp:6379", $errno, $error, 0.5);
    if ($primary === false) {
        echo "connect primary failed: $errno $error\n";
        return;
    }

    echo 'tracking replication stream from ', stream_socket_get_name($replica, true), "\n";
    stream_set_timeout($primary, 1);
    stream_set_timeout($replica, 1);
    try {
        while (true) {
            $readable = [$primary, $replica];
            $writable = $exceptional = null;
            if (stream_select($readable, $writable, $exceptional, null) === false) {
                throw new TransportError('stream_select failed');
            }
            foreach ($readable as $source) {
                $bytes = fread($source, 16384);
                if ($bytes === false || $bytes === '') {
                    return;
                }
                writeAll($source === $primary ? $replica : $primary, $bytes);
            }
        }
    } finally {
        fclose($primary);
        echo "replication stream closed\n";
    }
}

$primaryIp = $argv[1];
$listener = stream_socket_server('tcp://0.0.0.0:6380', $errno, $error);
if ($listener === false) {
    throw new RuntimeException("relay listen failed: $errno $error");
}
echo "replication relay listening on 6380\n";
while ($replica = @stream_socket_accept($listener, -1)) {
    try {
        forward($replica, $primaryIp);
    } catch (TransportError $error) {
        echo $error->getMessage(), "\n";
    } finally {
        fclose($replica);
    }
}
