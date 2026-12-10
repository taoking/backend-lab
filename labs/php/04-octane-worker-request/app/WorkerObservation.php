<?php

namespace OctaneLab;

use Illuminate\Http\Request;
use Laravel\Octane\Events\RequestReceived;
use WeakReference;

final class WorkerObservation
{
    public const ATTRIBUTE = 'lab.request-received';
    private static string $bootMarker;
    private static ?WeakReference $firstSample = null;

    public function started(): void
    {
        self::$bootMarker = bin2hex(random_bytes(8));
        self::$firstSample = null;
    }

    public static function worker(): array
    {
        return ['pid' => getmypid(), 'boot_marker' => self::$bootMarker];
    }

    public static function firstSample(): ?Request
    {
        return self::$firstSample?->get();
    }

    public function afterRebinding(RequestReceived $event): void
    {
        $request = $event->request;
        $marker = $request->header('X-Lab-Marker');
        if (!$request->isMethod('GET') || !$request->is('observe') || !self::validMarker($marker)) {
            return;
        }

        // A weak reference lets us compare with the first sample without keeping it alive.
        self::$firstSample ??= WeakReference::create($request);
        $root = $event->app;
        $sandbox = $event->sandbox;
        $readers = [];

        foreach ([
            'retain_first' => LabServiceProvider::RETAIN_FIRST,
            'use_current' => LabServiceProvider::USE_CURRENT,
        ] as $group => $binding) {
            // Check resolution before make(), so the probe cannot manufacture pre-warming evidence.
            $rootResolved = $root->resolved($binding);
            $sandboxResolved = $sandbox->resolved($binding);
            $rootReader = $root->make($binding);
            $sandboxReader = $sandbox->make($binding);

            $readers[$group] = [
                'root_already_resolved' => $rootResolved,
                'sandbox_already_resolved' => $sandboxResolved,
                'same_instance' => $rootReader === $sandboxReader,
                'root_instance_id' => spl_object_id($rootReader),
                'sandbox_instance_id' => spl_object_id($sandboxReader),
                'root_instance_marker' => $rootReader->instanceMarker,
                'sandbox_instance_marker' => $sandboxReader->instanceMarker,
            ];
        }

        // Pass only scalar evidence to the route, with no reference to either container.
        $request->attributes->set(self::ATTRIBUTE, [
            'marker' => $marker,
            'request_id' => spl_object_id($request),
            'root_id' => spl_object_id($root),
            'sandbox_id' => spl_object_id($sandbox),
            'distinct_containers' => $root !== $sandbox,
            'root_request_is_received' => $root->make('request') === $request,
            'sandbox_request_is_received' => $sandbox->make('request') === $request,
            'readers' => $readers,
        ]);
    }

    public static function validMarker(?string $marker): bool
    {
        return $marker !== null && preg_match('/\A[A-Z0-9_-]{1,24}\z/', $marker) === 1;
    }
}
