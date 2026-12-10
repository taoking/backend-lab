<?php

use Composer\InstalledVersions;
use Laravel\Octane\Events\RequestReceived;
use Laravel\Octane\Events\WorkerStarting;
use OctaneLab\LabServiceProvider;
use OctaneLab\WorkerObservation;

$config = require InstalledVersions::getInstallPath('laravel/octane').'/config/octane.php';

$config['warm'][] = LabServiceProvider::RETAIN_FIRST;
$config['warm'][] = LabServiceProvider::USE_CURRENT;

// Keep the built-in rebindings and observe after every default RequestReceived listener.
$config['listeners'][RequestReceived::class][] = WorkerObservation::class.'@afterRebinding';
$config['listeners'][WorkerStarting::class][] = WorkerObservation::class.'@started';

return $config;
