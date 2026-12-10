<?php

namespace QueueLab;

use Illuminate\Support\Facades\Redis;

final class Trace
{
    public static function record(string $queue, string $event, array $data = []): array
    {
        $row = self::row($queue, $event, $data);
        Redis::rpush("lab:$queue:events", json_encode($row, JSON_THROW_ON_ERROR));

        return $row;
    }

    public static function release(string $queue, int $target): void
    {
        $row = self::row($queue, 'release_signal', ['target_mono_ns' => $target]);
        // 同一条 Redis 事务让信号日志与业务放行同时可见。
        Redis::connection()->client()->transaction(static function ($transaction) use ($queue, $row): void {
            $transaction->rpush("lab:$queue:events", json_encode($row, JSON_THROW_ON_ERROR));
            $transaction->set("lab:$queue:release", '1');
        });
    }

    private static function row(string $queue, string $event, array $data): array
    {
        return [
            'event' => $event,
            'queue' => $queue,
            'role' => getenv('LAB_ROLE') ?: 'controller',
            'pid' => getmypid(),
            'mono_ns' => hrtime(true),
            'epoch_us' => (int) round(microtime(true) * 1_000_000),
        ] + $data;
    }

    public static function read(string $queue): array
    {
        return array_map(
            static fn (string $line): array => json_decode($line, true, flags: JSON_THROW_ON_ERROR),
            Redis::lrange("lab:$queue:events", 0, -1),
        );
    }
}
