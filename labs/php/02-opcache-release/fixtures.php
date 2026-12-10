<?php

const TARGET = '/run/opcache-release/release.php';
const MTIMES = ['v1' => 1700000000, 'v2' => 1700000060];

function fixture(string $version): string
{
    return __DIR__ . "/fixtures/$version.php";
}
