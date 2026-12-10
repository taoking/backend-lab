<?php

use Illuminate\Http\Request;
use Illuminate\Support\Facades\Route;
use OctaneLab\LabServiceProvider;
use OctaneLab\WorkerObservation;

Route::get('/ready', static fn () => response()->json(WorkerObservation::worker()));

Route::get('/observe', static function (Request $current) {
    $marker = $current->header('X-Lab-Marker');
    abort_unless(WorkerObservation::validMarker($marker), 400, 'Missing or invalid synthetic marker');

    $application = app();
    $retainFirst = $application->make(LabServiceProvider::RETAIN_FIRST);
    $useCurrent = $application->make(LabServiceProvider::USE_CURRENT);

    return response()->json([
        'worker' => WorkerObservation::worker(),
        'current_marker' => $marker,
        'current_request_id' => spl_object_id($current),
        'current_container_id' => spl_object_id($application),
        'current_request_is_bound' => $application->make('request') === $current,
        'request_received' => $current->attributes->get(WorkerObservation::ATTRIBUTE),
        'retain_first' => $retainFirst->read($current),
        'use_current' => $useCurrent->read($current),
    ]);
});
