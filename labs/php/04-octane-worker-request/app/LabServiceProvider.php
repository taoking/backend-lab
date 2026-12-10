<?php

namespace OctaneLab;

use Illuminate\Support\ServiceProvider;

final class LabServiceProvider extends ServiceProvider
{
    public const RETAIN_FIRST = 'lab.reader.retain-first';
    public const USE_CURRENT = 'lab.reader.use-current';

    public function register(): void
    {
        $this->app->singleton(self::RETAIN_FIRST, static fn () => new RequestReader(retainFirst: true));
        $this->app->singleton(self::USE_CURRENT, static fn () => new RequestReader(retainFirst: false));
    }
}
