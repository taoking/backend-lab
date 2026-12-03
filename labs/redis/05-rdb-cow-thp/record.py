"""Run both matrices and archive Docker, host-load and cleanup evidence."""

import argparse
import datetime
import os
from pathlib import Path
import platform
import shlex
import socket
import subprocess
import threading
import time


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DATA = ROOT / ".lab-data/redis-05"
COMPOSE = ["docker", "compose", "-p", "lab-redis", "-f", "compose.yaml"]
PROJECT = "label=com.docker.compose.project=lab-redis"
EXPERIMENT = "redis-05-rdb-cow-thp"
PS = ["docker", "ps", "--no-trunc", "--format",
      '{{.ID}} {{.Image}} {{.Names}} {{.Label "org.backend-lab.experiment"}}']
EVENT_FORMAT = ('{{.TimeNano}} {{.Action}} {{.Actor.ID}} {{index .Actor.Attributes "image"}} '
                '{{index .Actor.Attributes "name"}} {{index .Actor.Attributes "org.backend-lab.experiment"}}')
EVENTS = ["docker", "events", "--filter", "type=container", "--filter", "event=start",
          "--filter", "event=die", "--format", EVENT_FORMAT]


def timestamp(epoch=None):
    return datetime.datetime.fromtimestamp(
        time.time() if epoch is None else epoch, datetime.timezone.utc
    ).isoformat(timespec="microseconds")


def log_command(log, args, timeout=20):
    print(f"$ {shlex.join(args)}", file=log, flush=True)
    result = subprocess.run(args, cwd=HERE, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=timeout, check=False)
    log.write(result.stdout)
    print(f"exit={result.returncode}", file=log, flush=True)
    result.check_returncode()
    return result.stdout


def stage(log, *actions):
    for action in actions:
        print(f"$ ./run.sh {action}  utc={timestamp()}", file=log, flush=True)
        process = subprocess.run(["./run.sh", action], cwd=HERE, timeout=750,
                                 stdout=log, stderr=subprocess.STDOUT)
        print(f"exit={process.returncode}  utc={timestamp()}", file=log, flush=True)
        process.check_returncode()


def resources(log):
    log_command(log, COMPOSE + ["ps", "-a"])
    containers = log_command(log, ["docker", "ps", "-aq", "--filter", PROJECT])
    networks = log_command(log, ["docker", "network", "ls", "-q", "--filter", PROJECT])
    volumes = log_command(log, ["docker", "volume", "ls", "-q", "--filter", PROJECT])
    print(f"data_directory_exists={DATA.exists()}", file=log, flush=True)
    with socket.socket() as port:
        port.bind(("127.0.0.1", 13479))
    print("tcp_bind=127.0.0.1:13479 free", file=log, flush=True)
    if containers or networks or volumes or DATA.exists():
        raise RuntimeError("lab-redis resources remain")


def watch(stop, log, failures):
    while not stop.is_set():
        try:
            print(f"utc={timestamp()} host_load_1_5_15={os.getloadavg()}", file=log, flush=True)
            log_command(log, PS)
        except (subprocess.SubprocessError, OSError) as error:
            failures.append(error)
            print(f"monitor_error={error}", file=log, flush=True)
        stop.wait(1)


def record(out):
    out.mkdir(parents=True)
    started = time.time()
    with (out / "environment.txt").open("w") as env:
        print(f"utc={timestamp(started)} host={platform.platform()} host_python={platform.python_version()}", file=env)
        log_command(env, ["git", "rev-parse", "--short", "HEAD"])
        log_command(env, ["docker", "version", "--format", "client={{.Client.Version}} server={{.Server.Version}}"])
        log_command(env, COMPOSE + ["version", "--short"])
        log_command(env, ["docker", "info", "--format",
                          "system={{.OperatingSystem}} kernel={{.KernelVersion}} arch={{.Architecture}} vm_cpus={{.NCPU}} vm_bytes={{.MemTotal}}"])
        images = log_command(env, COMPOSE + ["config", "--images"]).splitlines()
        for image in images:
            log_command(env, ["docker", "image", "inspect", image, "--format",
                              "id={{.Id}} arch={{.Architecture}} os={{.Os}} digests={{json .RepoDigests}}"])
        resources(env)
        foreign = [line for line in log_command(env, PS).splitlines()
                   if EXPERIMENT not in line]
        if foreign:
            raise RuntimeError("foreign Docker containers remain in preflight")

    stop = threading.Event()
    failures = []
    with (out / "docker-events.txt").open("w") as events, (out / "host-load.txt").open("w") as load:
        monitor = threading.Thread(target=watch, args=(stop, load, failures))
        event_stream = subprocess.Popen(EVENTS + ["--since", timestamp(started)], stdout=events, stderr=events)
        monitor.start()
        try:
            with (out / "fresh.txt").open("w") as log:
                stage(log, "up", "seed", "run")
            with (out / "after-reset.txt").open("w") as log:
                stage(log, "reset", "seed", "run")
        finally:
            try:
                with (out / "cleanup.txt").open("w") as log:
                    stage(log, "down")
                    resources(log)
                    log_command(log, PS)
            finally:
                finished = time.time()
                stop.set()
                monitor.join(timeout=25)
                if event_stream.poll() is None:
                    event_stream.terminate()
                    event_stream.wait(timeout=10)
                else:
                    failures.append(RuntimeError("Docker live events stopped early"))
                with (out / "docker-event-replay.txt").open("w") as log:
                    log_command(log, EVENTS + ["--since", timestamp(started), "--until", timestamp(finished)])
    if failures:
        raise RuntimeError(f"monitoring evidence incomplete: {failures}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path, help="new directory for raw evidence")
    record(parser.parse_args().archive)
