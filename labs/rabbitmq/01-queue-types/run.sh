#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"

compose() {
    docker compose -f ../_env/compose.yaml -p lab-rabbitmq "$@"
}

queue_state() {
    compose exec -T rabbitmq rabbitmqctl -q --formatter json list_queues \
        -p queue-types name type messages_ready messages_unacknowledged --timeout 5 </dev/null
}

wait_for_zero_deliveries() {
    local queue_type="$1" max_samples=10 sample queues status
    printf 'Broker samples for %s (max %s, sleep 1s between samples)\n' "$queue_type" "$max_samples"
    for ((sample = 1; sample <= max_samples; sample++)); do
        queues=$(queue_state) || return 1
        if php experiment.php broker "$queue_type" "$sample" <<<"$queues"; then
            return 0
        else
            status=$?
        fi
        # 只有有效的非零计数值得重试，查询或解析异常立即退出。
        if [[ "$status" != 3 ]]; then
            return "$status"
        fi
        if (( sample < max_samples )); then
            sleep 1
        fi
    done
    printf 'Broker did not report ready=0 and unacknowledged=0 for %s\n' "$queue_type" >&2
    return 1
}

case "${1:-}" in
    up)
        composer install --no-interaction --no-progress
        compose up -d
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
        queue_state | php experiment.php broker
        php experiment.php seed
        ;;
    run)
        for queue_type in classic quorum stream; do
            php experiment.php consume "$queue_type" A
            if [[ "$queue_type" != stream ]]; then
                wait_for_zero_deliveries "$queue_type"
            fi
            php experiment.php consume "$queue_type" B
        done
        ;;
    reset)
        php experiment.php reset
        queue_state | php experiment.php broker
        ;;
    down)
        compose down --volumes
        rm -rf -- ../.lab-data/queue-types
        ;;
    *)
        printf '用法 %s {up|seed|run|reset|down}\n' "$0" >&2
        exit 2
        ;;
esac
