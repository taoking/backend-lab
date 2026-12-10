<?php

namespace QueueLab;

use Illuminate\Contracts\Queue\Job;
use Illuminate\Queue\Events\JobExceptionOccurred;
use Illuminate\Queue\Events\JobFailed;
use Illuminate\Queue\Events\JobPopping;
use Illuminate\Queue\Events\JobProcessed;
use Illuminate\Queue\Events\JobProcessing;
use Illuminate\Queue\Events\JobTimedOut;
use Illuminate\Queue\Events\WorkerIdle;
use Illuminate\Queue\Events\WorkerStarting;
use Illuminate\Support\Facades\Event;
use Illuminate\Support\Facades\Redis;
use Illuminate\Support\ServiceProvider;

final class QueueObservation extends ServiceProvider
{
    public function boot(): void
    {
        if (! getenv('LAB_ROLE')) {
            return;
        }

        $poll = 0;
        Event::listen(WorkerStarting::class, static function (WorkerStarting $event): void {
            $config = config("queue.connections.{$event->connectionName}");
            Trace::record($event->queue, 'worker_start', [
                'connection' => $event->connectionName,
                'driver' => $config['driver'],
                'redis_client' => config('database.redis.client'),
                'retry_after' => $config['retry_after'],
                'block_for' => $config['block_for'],
                'timeout' => $event->workerOptions->timeout,
                'tries' => $event->workerOptions->maxTries,
                'sleep' => $event->workerOptions->sleep,
            ]);
        });
        Event::listen(JobPopping::class, static function (JobPopping $event) use (&$poll): void {
            Trace::record($event->queue, 'poll_start', ['poll' => ++$poll]);
        });
        Event::listen(WorkerIdle::class, static function (WorkerIdle $event) use (&$poll): void {
            // Worker::daemon 在 getNextJob 返回空后发出此事件。
            Trace::record($event->queue, 'poll_empty', ['poll' => $poll]);
        });
        Event::listen(JobProcessing::class, static function (JobProcessing $event) use (&$poll): void {
            $queue = $event->job->getQueue();
            $reserved = "queues:$queue:reserved";
            // 读取 Laravel Lua 刚写入的真实 ZSET 成员与分值。
            $members = [];
            foreach (Redis::zrange($reserved, 0, -1) as $member) {
                $score = Redis::zscore($reserved, $member);
                $payload = json_decode($member, true, flags: JSON_THROW_ON_ERROR);
                $members[] = ['uuid' => $payload['uuid'], 'attempt' => $payload['attempts'], 'score' => (int) $score];
            }
            Trace::record($queue, 'job_processing', self::identity($event->job) + [
                'poll' => $poll,
                'reserved_key' => $reserved,
                'reserved' => $members,
                'job_timeout' => $event->job->timeout(),
            ]);
        });
        Event::listen(JobProcessed::class, static function (JobProcessed $event): void {
            $queue = $event->job->getQueue();
            Trace::record($queue, 'job_processed', self::identity($event->job) + [
                'reserved_count' => Redis::zcard("queues:$queue:reserved"),
            ]);
        });
        foreach ([JobExceptionOccurred::class, JobFailed::class, JobTimedOut::class] as $eventType) {
            Event::listen($eventType, static function (object $event): void {
                Trace::record($event->job->getQueue(), class_basename($event), self::identity($event->job) + [
                    'exception' => isset($event->exception) ? $event->exception::class : null,
                ]);
            });
        }
    }

    private static function identity(Job $job): array
    {
        return ['uuid' => $job->uuid(), 'attempt' => $job->attempts()];
    }
}
