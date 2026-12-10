<?php

namespace QueueLab;

use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Queue\Queueable;
use Illuminate\Support\Facades\Redis;

final class IncrementJob implements ShouldQueue
{
    use Queueable;

    public function __construct(public string $labQueue)
    {
    }

    public function handle(): void
    {
        $identity = ['uuid' => $this->job->uuid(), 'attempt' => $this->attempts()];
        Trace::record($this->labQueue, 'job_start', $identity);

        // 两组的首次执行都等同一个由控制器定时发出的放行信号。
        if ($this->attempts() === 1) {
            while (Redis::get("lab:{$this->labQueue}:release") === null) {
                usleep(20_000);
            }
            Trace::record($this->labQueue, 'release_seen', $identity);
        }

        $count = Redis::incr("lab:{$this->labQueue}:writes");
        Trace::record($this->labQueue, 'business_write', $identity + ['result' => $count]);
        Trace::record($this->labQueue, 'job_end', $identity);
    }
}
