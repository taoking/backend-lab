<?php

namespace OctaneLab;

use Illuminate\Http\Request;

final class RequestReader
{
    public readonly string $instanceMarker;
    private int $calls = 0;
    private ?Request $first = null;

    public function __construct(private readonly bool $retainFirst)
    {
        $this->instanceMarker = bin2hex(random_bytes(8));
    }

    public function read(Request $current): array
    {
        $source = $this->retainFirst ? ($this->first ??= $current) : $current;

        return [
            'instance_marker' => $this->instanceMarker,
            'instance_id' => spl_object_id($this),
            'call' => ++$this->calls,
            'current_request_id' => spl_object_id($current),
            'read_request_id' => spl_object_id($source),
            'read_is_current' => $source === $current,
            'read_is_first_sample' => $source === WorkerObservation::firstSample(),
            'read_marker' => $source->header('X-Lab-Marker'),
        ];
    }
}
