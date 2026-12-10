<?php

use Illuminate\Foundation\Application;
use OctaneLab\LabServiceProvider;

return Application::configure(basePath: dirname(__DIR__))
    ->withProviders([LabServiceProvider::class])
    ->withRouting(using: static function (): void {
        require dirname(__DIR__).'/routes/web.php';
    })
    ->create();
