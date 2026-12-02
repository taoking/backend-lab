#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
data_dir="$(cd -- .. && pwd -P)/.lab-data/dead-letter-retry"

compose() {
    docker compose -f ../_env/compose.yaml -f compose.override.yaml -p lab-rabbitmq "$@"
}

check_project() {
    local containers container source
    containers=$(docker ps -aq --filter label=com.docker.compose.project=lab-rabbitmq)
    for container in $containers; do
        source=$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/var/lib/rabbitmq"}}{{.Source}}{{end}}{{end}}' "$container")
        if [[ "$source" != "$data_dir" ]]; then
            printf '实验项目已被其他运行实例占用（容器 %s）。\n' "$container" >&2
            return 1
        fi
    done
}

check_topology() {
    local queues bindings
    queues=$(compose exec -T rabbitmq rabbitmqctl -q --formatter json list_queues -p dead-letter-retry \
        name type durable arguments policy operator_policy messages_ready messages_unacknowledged consumers \
        --timeout 5 </dev/null)
    bindings=$(compose exec -T rabbitmq rabbitmqctl -q --formatter json list_bindings -p dead-letter-retry \
        source_name destination_name destination_kind routing_key --timeout 5 </dev/null)
    php experiment.php verify "$1" "$queues" "$bindings"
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
    seed)
        php experiment.php seed
        check_topology seed
        ;;
    run)
        check_topology A
        php experiment.php run A
        check_topology B
        php experiment.php run B
        ;;
    reset)
        php experiment.php reset
        ;;
    down)
        compose down --volumes </dev/null
        rm -rf -- "$data_dir"
        ;;
esac
