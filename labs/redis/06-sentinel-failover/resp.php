<?php

declare(strict_types=1);

final class TransportError extends RuntimeException {}
final class RedisReplyError extends RuntimeException {}

function writeAll($socket, string $data): void
{
    while ($data !== '') {
        $written = @fwrite($socket, $data);
        if ($written === false || $written === 0) {
            throw new TransportError('socket write failed');
        }
        $data = substr($data, $written);
    }
}

final class Resp
{
    private $socket;
    public string $address;
    public string $wire = '';

    public function __construct(string $host, int $port = 6379)
    {
        $this->address = "$host:$port";
        $this->socket = @stream_socket_client("tcp://{$this->address}", $errno, $error, 0.2);
        if ($this->socket === false) {
            throw new TransportError("connect {$this->address}: $errno $error");
        }
        stream_set_timeout($this->socket, 0, 800000);
    }

    public function command(string ...$args): mixed
    {
        $this->wire = '';
        $request = '*' . count($args) . "\r\n";
        foreach ($args as $arg) {
            $request .= '$' . strlen($arg) . "\r\n" . $arg . "\r\n";
        }
        writeAll($this->socket, $request);
        return $this->readReply();
    }

    private function readReply(): mixed
    {
        $line = @fgets($this->socket);
        if ($line === false || !str_ends_with($line, "\r\n")) {
            $state = stream_get_meta_data($this->socket);
            $reason = $state['timed_out'] ? 'timeout' : 'closed or incomplete response';
            throw new TransportError("read {$this->address}: $reason");
        }
        $this->wire .= $line;
        $body = substr($line, 1, -2);
        return match ($line[0]) {
            '+' => $body,
            '-' => throw new RedisReplyError($body),
            ':' => (int) $body,
            '$' => $this->readBulk((int) $body),
            '*' => $this->readArray((int) $body),
            default => throw new UnexpectedValueException("unexpected RESP prefix: {$line[0]}"),
        };
    }

    private function readBulk(int $length): ?string
    {
        if ($length === -1) {
            return null;
        }

        $value = '';
        while (strlen($value) < $length + 2) {
            $part = @fread($this->socket, $length + 2 - strlen($value));
            if ($part === false || $part === '') {
                throw new TransportError("read {$this->address}: incomplete bulk response");
            }
            $value .= $part;
        }
        $this->wire .= $value;
        return substr($value, 0, $length);
    }

    private function readArray(int $length): ?array
    {
        if ($length === -1) {
            return null;
        }

        $items = [];
        for ($i = 0; $i < $length; $i++) {
            $items[] = $this->readReply();
        }
        return $items;
    }
}
