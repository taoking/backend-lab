<?php

declare(strict_types=1);

namespace QueueLab;

use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Queue\Queueable;
use Illuminate\Support\Facades\Redis;
use PDOException;
use Throwable;

final class PostLedgerJob implements ShouldQueue
{
    use Queueable;

    public function __construct(public string $labQueue, public string $businessId, public bool $deduplicate)
    {
    }

    public function handle(): void
    {
        $identity = [
            'uuid' => $this->job->uuid(),
            'attempt' => $this->attempts(),
            'business_id' => $this->businessId,
        ];
        Trace::record($this->labQueue, 'job_start', $identity);

        // 两臂均由控制器按照 A 进入 handle 的时间定时放行。
        if ($this->attempts() === 1) {
            while (Redis::get("lab:{$this->labQueue}:release") === null) {
                usleep(20_000);
            }
            Trace::record($this->labQueue, 'release_seen', $identity);
        }

        $outcome = $this->post($identity);
        Trace::record($this->labQueue, 'job_end', $identity + ['outcome' => $outcome]);
    }

    private function post(array $identity): string
    {
        $db = Ledger::connect();
        $identity['mysql_connection_id'] = Ledger::connectionId($db);
        $db->beginTransaction();
        Trace::record($this->labQueue, 'transaction_begin', $identity);
        try {
            if ($this->deduplicate) {
                try {
                    Ledger::claim($db, $this->businessId);
                } catch (PDOException $exception) {
                    [$sqlstate, $error] = $exception->errorInfo ?? [null, null];
                    // 只在去重 INSERT 的作用域内解释这一个 MySQL 错误。
                    if ($sqlstate !== '23000' || (int) $error !== 1062) {
                        throw $exception;
                    }
                    Trace::record($this->labQueue, 'claim_duplicate', $identity + [
                        'sqlstate' => $sqlstate, 'mysql_error' => (int) $error,
                        'mysql_message' => $exception->errorInfo[2],
                    ]);
                    $db->rollBack();
                    Trace::record($this->labQueue, 'transaction_rollback', $identity);
                    return 'duplicate';
                }
                Trace::record($this->labQueue, 'claim_inserted', $identity);
            }

            Ledger::write($db, $this->businessId);
            $db->commit();
            Trace::record($this->labQueue, 'transaction_commit', $identity + ['amount_cents' => Ledger::AMOUNT_CENTS]);
            return 'posted';
        } catch (Throwable $exception) {
            if ($db->inTransaction()) {
                $db->rollBack();
            }
            throw $exception;
        }
    }
}
