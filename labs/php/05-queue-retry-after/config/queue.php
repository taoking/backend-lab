<?php

return [
    'default' => 'redis',
    'connections' => [
        'redis' => [
            'driver' => 'redis',
            'connection' => 'default',
            'queue' => env('LAB_QUEUE', 'php05'),
            'retry_after' => (int) env('LAB_RETRY_AFTER', 20),
            'block_for' => null,
            'after_commit' => false,
        ],
    ],
    'failed' => ['driver' => 'null'],
];
