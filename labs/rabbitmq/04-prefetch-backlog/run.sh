#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
data_dir="$(cd -- .. && pwd -P)/.lab-data/prefetch-backlog"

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
    queues=$(compose exec -T rabbitmq rabbitmqctl -q --formatter json list_queues -p prefetch-backlog \
        name type durable arguments policy operator_policy messages_ready messages_unacknowledged consumers \
        --timeout 5 </dev/null)
    bindings=$(compose exec -T rabbitmq rabbitmqctl -q --formatter json list_bindings -p prefetch-backlog \
        source_name destination_name destination_kind routing_key --timeout 5 </dev/null)
    php experiment.php verify "$1" "$queues" "$bindings"
}

query_queue_stats() {
    local queue="$1" queues
    queues=$(compose exec -T rabbitmq rabbitmqctl -q --formatter json list_queues -p prefetch-backlog \
        name messages_ready messages_unacknowledged consumers --timeout 5 </dev/null)
    php experiment.php queue-stats "$queue" "$queues"
}

query_channel_stats() {
    local channels
    channels=$(compose exec -T rabbitmq rabbitmqctl -q --formatter json list_channels \
        vhost consumer_count prefetch_count messages_unacknowledged --timeout 5 </dev/null)
    php experiment.php channel-stats "$channels"
}

active_tmp_dir=""
active_pids=()

cleanup_active() {
    local pid
    for pid in "${active_pids[@]:-}"; do
        if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
            kill "$pid" 2>/dev/null || true
            wait "$pid" 2>/dev/null || true
        fi
    done
    active_pids=()
    if [[ -n "$active_tmp_dir" && -d "$active_tmp_dir" ]]; then
        rm -rf -- "$active_tmp_dir"
    fi
    active_tmp_dir=""
}
trap cleanup_active EXIT

run_group() {
    local group="$1" queue="$2" prefetch="$3"
    local tmp_dir fast_pid="" slow_pid=""

    check_topology "pre-$group"

    tmp_dir=$(mktemp -d "${TMPDIR:-/tmp}/lab04-${group}.XXXXXX")
    active_tmp_dir="$tmp_dir"
    active_pids=()

    local stop_file="$tmp_dir/stop"
    local pub_done="$tmp_dir/pub.done"
    local pub_report="$tmp_dir/pub.json"
    local fast_report="$tmp_dir/fast.json"
    local slow_report="$tmp_dir/slow.json"
    local fast_ack_log="$tmp_dir/fast.acked"
    local slow_ack_log="$tmp_dir/slow.acked"
    local samples_file="$tmp_dir/samples.jsonl"
    : > "$fast_ack_log"
    : > "$slow_ack_log"

    # 1. 先启动快/慢两个独立 PHP CLI 消费者进程，消除启动竞态
    php experiment.php consume "$group" fast "$stop_file" "$fast_report" "$fast_ack_log" </dev/null &
    fast_pid=$!
    active_pids+=("$fast_pid")
    php experiment.php consume "$group" slow "$stop_file" "$slow_report" "$slow_ack_log" </dev/null &
    slow_pid=$!
    active_pids+=("$slow_pid")

    # 2. 轮询 Broker 确认目标队列 consumers == 2 后再灌入突发负载
    local attempt ready unacked consumers
    consumers=0
    for ((attempt = 1; attempt <= 50; attempt++)); do
        if ! kill -0 "$fast_pid" 2>/dev/null || ! kill -0 "$slow_pid" 2>/dev/null; then
            printf 'Group %s consumer exited prematurely before ready.\n' "$group" >&2
            return 1
        fi
        read -r ready unacked consumers < <(query_queue_stats "$queue")
        if [[ "$consumers" -eq 2 ]]; then
            break
        fi
        sleep 0.2
    done
    if [[ "$consumers" -ne 2 ]]; then
        printf 'Group %s timed out waiting for 2 consumers (got %s).\n' "$group" "$consumers" >&2
        return 1
    fi
    printf '{"event":"consumers_ready","group":"%s","queue":"%s","prefetch":%s,"consumers":%s}\n' \
        "$group" "$queue" "$prefetch" "$consumers"

    # 3. 独立发布者一次性突发灌入 200 条持久化消息并等待全部 Publisher Confirm
    local start_ms poll_start_ms poll_end_ms elapsed_ms sleep_ms fast_acked slow_acked total_acked
    start_ms=$(php experiment.php now-ms)
    php experiment.php publish "$group" "$pub_report" "$pub_done" </dev/null

    # 4. 排空期间按 200 ms 步进采集实时 Ready（passive declare）与 Unacked（list_channels）
    local deadline_ms=$((start_ms + 60000)) per_consumer_max per_consumer_json
    while true; do
        poll_start_ms=$(php experiment.php now-ms)
        if ! kill -0 "$fast_pid" 2>/dev/null || ! kill -0 "$slow_pid" 2>/dev/null; then
            printf 'Group %s consumer exited unexpectedly during drain.\n' "$group" >&2
            return 1
        fi

        read -r ready consumers < <(php experiment.php passive-stats "$queue")
        read -r unacked per_consumer_max per_consumer_json < <(query_channel_stats)
        poll_end_ms=$(php experiment.php now-ms)
        elapsed_ms=$((poll_end_ms - start_ms))
        printf '{"elapsed_ms":%d,"ready":%d,"unacked":%d,"per_consumer_max":%d,"per_consumer":%s,"consumers":%d}\n' \
            "$elapsed_ms" "$ready" "$unacked" "$per_consumer_max" "$per_consumer_json" "$consumers" >> "$samples_file"

        fast_acked=$(wc -l < "$fast_ack_log" | tr -d ' ')
        slow_acked=$(wc -l < "$slow_ack_log" | tr -d ' ')
        total_acked=$((fast_acked + slow_acked))

        if [[ "$total_acked" -ge 200 && "$ready" -eq 0 && "$unacked" -eq 0 ]]; then
            break
        fi
        if [[ "$poll_end_ms" -ge "$deadline_ms" ]]; then
            printf 'Group %s timed out draining queue (acked=%s ready=%s unacked=%s).\n' \
                "$group" "$total_acked" "$ready" "$unacked" >&2
            return 1
        fi

        sleep_ms=$((200 - (poll_end_ms - poll_start_ms)))
        if [[ "$sleep_ms" -gt 0 ]]; then
            sleep "$(printf '0.%03d' "$sleep_ms")"
        fi
    done

    # 5. 通知双消费者优雅退出，等待 Quorum 队列 5s 指标周期刷新归零后执行 post 权威核验
    touch "$stop_file"
    wait "$fast_pid"
    wait "$slow_pid"
    active_pids=()

    for ((attempt = 1; attempt <= 40; attempt++)); do
        read -r ready unacked consumers < <(query_queue_stats "$queue")
        if [[ "$consumers" -eq 0 && "$ready" -eq 0 && "$unacked" -eq 0 ]]; then
            break
        fi
        sleep 0.2
    done

    check_topology "post-$group"
    php experiment.php summarize "$group" "$pub_report" "$fast_report" "$slow_report" "$samples_file"

    rm -rf -- "$tmp_dir"
    active_tmp_dir=""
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
        run_group A q_prefetch_0 0
        run_group B q_prefetch_1 1
        run_group C q_prefetch_10 10
        ;;
    reset)
        php experiment.php reset
        ;;
    down)
        compose down --volumes </dev/null
        rm -rf -- "$data_dir"
        ;;
esac
