<?php

use Illuminate\Foundation\Application;
use QueueLab\QueueObservation;

return Application::configure(basePath: dirname(__DIR__))
    ->withProviders([QueueObservation::class])
    ->withExceptions()
    ->create();
