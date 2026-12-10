<?php

return [
    'redis' => [
        'client' => 'predis',
        'default' => [
            'host' => 'redis',
            'port' => 6379,
            'database' => 0,
            'timeout' => 1,
            'read_write_timeout' => 1,
        ],
    ],
];
