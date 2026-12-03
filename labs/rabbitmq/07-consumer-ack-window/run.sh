#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
data_dir="$(cd -- .. && pwd -P)/.lab-data/consumer-ack-window"

compose() {
    docker compose -f ../_env/compose.yaml -f compose.override.yaml -p lab-rabbitmq "$@"
}

check_project() {
    local containers container source
    containers=$(docker ps -aq --filter label=com.docker.compose.project=lab-rabbitmq)
    for container in $containers; do
        source=$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/var/lib/rabbitmq"}}{{.Source}}{{end}}{{end}}' "$container")
        if [[ "$source" != "$data_dir/broker" ]]; then
            printf '实验项目已被其他运行实例占用（容器 %s）。\n' "$container" >&2
            return 1
        fi
    done
}

case "${1:-}" in
    up|seed|run|reset|down) check_project ;;
    *)
        printf '用法 %s {up|seed|run|reset|down}\n' "$0" >&2
        exit 2
        ;;
esac

case "$1" in
    up)
        composer install --no-interaction --no-progress </dev/null
        mkdir -p "$data_dir"
        compose up -d </dev/null
        for ((attempt = 1; attempt <= 30; attempt++)); do
            if output=$(php experiment.php probe 2>&1); then
                printf '%s\n' "$output"
                exit 0
            fi
            sleep 1
        done
        printf '%s\n' "$output" >&2
        compose logs --tail 30 rabbitmq >&2
        exit 1
        ;;
    seed) php experiment.php seed ;;
    run)
        container_id=$(compose ps -q rabbitmq)
        test -n "$container_id"
        printf 'container_before_run=%s\n' "$container_id"
        php experiment.php run A
        php experiment.php run B
        after=$(compose ps -q rabbitmq)
        printf 'container_after_run=%s\n' "$after"
        [[ "$after" == "$container_id" ]]
        ;;
    reset) php experiment.php reset ;;
    down)
        compose down --volumes </dev/null
        rm -rf -- "$data_dir"
        ;;
esac
