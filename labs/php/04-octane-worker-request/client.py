"""Read raw HTTP evidence and check the preregistered three-request matrix."""

import http.client
import json
import sys
import time


def get(path, marker=None):
    connection = http.client.HTTPConnection("127.0.0.1", 13702, timeout=3)
    try:
        headers = {} if marker is None else {"X-Lab-Marker": marker}
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        return response.status, response.read().decode("utf-8", errors="replace")
    finally:
        connection.close()


def ready(previous=None):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        try:
            status, body = get("/ready")
            if status == 200:
                worker = json.loads(body)
                if worker["pid"] > 0 and worker["boot_marker"] != previous:
                    print(body)
                    return
            last_result = f"HTTP {status} {body[:300]}"
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as error:
            last_result = str(error)
        time.sleep(0.25)
    raise ValueError(f"worker readiness timed out: {last_result}")


def require(condition, marker, explanation):
    if not condition:
        raise ValueError(f"sample {marker}: {explanation}")


def check_observations(markers, samples):
    first = samples[0]
    groups = ("retain_first", "use_current")
    results = {group: [] for group in groups}

    for sequence, (marker, sample) in enumerate(zip(markers, samples), start=1):
        require(sample["worker"] == first["worker"], marker, "worker changed")
        trace = sample["request_received"]
        current_id = sample["current_request_id"]
        require(trace["marker"] == sample["current_marker"] == marker, marker, "input marker mismatch")
        require(trace["distinct_containers"] and trace["root_id"] != trace["sandbox_id"],
                marker, "root container and sandbox were not distinct")
        require(trace["root_request_is_received"] and trace["sandbox_request_is_received"],
                marker, "request rebinding did not match the event object")
        require(trace["sandbox_id"] == sample["current_container_id"] and
                trace["request_id"] == current_id and sample["current_request_is_bound"],
                marker, "route did not use the observed sandbox and request")

        for group in groups:
            reader = sample[group]
            binding = trace["readers"][group]
            require(binding["root_already_resolved"] and binding["sandbox_already_resolved"] and
                    binding["same_instance"], marker, f"{group} was not shared from the warm root")
            require(binding["root_instance_id"] == binding["sandbox_instance_id"] ==
                    reader["instance_id"] == first[group]["instance_id"] and
                    binding["root_instance_marker"] == binding["sandbox_instance_marker"] ==
                    reader["instance_marker"] == first[group]["instance_marker"],
                    marker, f"{group} instance changed")
            require(reader["call"] == sequence and reader["current_request_id"] == current_id,
                    marker, f"{group} call did not align with the sample")
            results[group].append(reader["read_marker"])

        require(sample["retain_first"]["instance_id"] != sample["use_current"]["instance_id"],
                marker, "the two bindings returned the same reader")
        retained = sample["retain_first"]
        control = sample["use_current"]
        first_call = sequence == 1
        require(retained["read_is_first_sample"] and
                retained["read_request_id"] == first["current_request_id"] and
                retained["read_is_current"] is first_call, marker, "retained first object was not established")
        require(control["read_is_current"] and control["read_request_id"] == current_id and
                control["read_is_first_sample"] is first_call, marker, "current object was not established")

    for group, read_markers in results.items():
        stale = sum(read != current for read, current in zip(read_markers, markers))
        print(f"{group}: reads={' '.join(map(str, read_markers))} stale={stale}/{len(markers)}")

    if results["retain_first"] != [markers[0]] * len(markers) or results["use_current"] != markers:
        print("CONTRADICTED: sources established, but observed markers diverged from the matrix")
        return 1
    print("SUPPORTED: worker, singleton identity, request bindings and read sources match the design")
    return 0


def run(markers):
    if len(markers) != 3 or len(set(markers)) != 3:
        raise ValueError("expected three unique synthetic markers from seed")
    samples = []
    failures = []
    for marker in markers:
        print(f"> GET /observe  X-Lab-Marker: {marker}")
        try:
            status, body = get("/observe", marker)
            print(f"< HTTP {status}")
            print(body)
            require(status == 200, marker, "HTTP request failed")
            samples.append(json.loads(body))
        except (OSError, http.client.HTTPException, ValueError) as error:
            failures.append(f"{marker}: {error}")
    if failures:
        raise ValueError(", ".join(failures))
    return check_observations(markers, samples)


if __name__ == "__main__":
    try:
        if sys.argv[1] == "ready":
            previous = json.loads(sys.argv[2])["boot_marker"] if len(sys.argv) == 3 else None
            ready(previous)
        elif sys.argv[1] == "run":
            sys.exit(run(sys.argv[2].split()))
        else:
            raise ValueError("expected ready or run")
    except (KeyError, TypeError, ValueError) as error:
        sys.exit(f"INVALID: {error}")
