#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
data_dir="$(cd .. && pwd -P)/.lab-data/dlx-recovery"
vhost=dlx-recovery

compose() {
    docker compose -f ../_env/compose.yaml -f compose.override.yaml -p lab-rabbitmq "$@"
}

broker() {
    compose exec -T rabbitmq "$@" </dev/null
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

check_runtime() {
    local timeout flags
    timeout=$(broker rabbitmqctl -q eval 'application:get_env(rabbit, dead_letter_worker_publisher_confirm_timeout).')
    printf 'dead_letter_worker_publisher_confirm_timeout=%s\n' "$timeout"
    [[ "$timeout" == '{ok,3000}' ]]
    flags=$(broker rabbitmqctl -q --formatter json list_feature_flags name state)
    php -r '
        $flags = array_column(json_decode($argv[1], true, flags: JSON_THROW_ON_ERROR), "state", "name");
        $state = $flags["stream_queue"] ?? "missing";
        echo "feature_flag_stream_queue=$state\n";
        exit($state === "enabled" ? 0 : 1);
    ' "$flags"
}

install_policy() {
    local group=$1 strategy=$2
    local definition
    definition=$(printf '{"dead-letter-exchange":"lab06.%s.dead","dead-letter-routing-key":"delivery.failed","overflow":"reject-publish","dead-letter-strategy":"%s"}' "$group" "$strategy")
    broker rabbitmqctl set_policy -p "$vhost" --apply-to quorum_queues "lab06-$group" "^lab06\\.$group\\.source$" "$definition"
    php experiment.php seed "$group"
}

check_topology() {
    local group=$1 phase=$2 queues bindings
    queues=$(broker rabbitmqctl -q --formatter json list_queues -p "$vhost" \
        name type durable policy operator_policy messages_ready messages_unacknowledged consumers --timeout 5)
    bindings=$(broker rabbitmqctl -q --formatter json list_bindings -p "$vhost" \
        source_name destination_name destination_kind routing_key --timeout 5)
    php experiment.php verify "$group" "$phase" "$queues" "$bindings"
}

rejected_sample() {
    local strategy=$1 metrics
    # 监控端口只在容器内访问，取隔离 Broker 上的 Quorum 策略标签。
    metrics=$(broker wget -T 3 -qO- http://127.0.0.1:15692/metrics)
    awk -v strategy="$strategy" '
        /^rabbitmq_global_messages_dead_lettered_rejected_total\{/ &&
        index($0, "queue_type=\"rabbit_quorum_queue\"") &&
        index($0, "dead_letter_strategy=\"" strategy "\"") { print; found = 1 }
        END { if (!found) exit 1 }
    ' <<< "$metrics"
}

wait_rejected() {
    local strategy=$1 previous=$2 sample current attempt
    for ((attempt = 1; attempt <= 30; attempt++)); do
        sample=$(rejected_sample "$strategy") || return
        current=${sample##* }
        # Prometheus 以 0.0、1.0 等浮点形式输出整数计数。
        if awk -v current="$current" -v previous="$previous" 'BEGIN { exit !(current == previous + 1) }'; then
            printf 'rejected_after %s\nrejected_counter_delta=1\n' "$sample"
            return
        fi
        if awk -v current="$current" -v previous="$previous" 'BEGIN { exit !(current > previous + 1) }'; then
            break
        fi
        sleep 0.2
    done
    printf '拒绝计数与单条实验消息不匹配：before=%s after=%s\n' "$previous" "$current" >&2
    return 1
}

worker_warnings() {
    local logs
    logs=$(compose logs --no-color --no-log-prefix rabbitmq) || return
    awk 'index($0, "Cannot forward any dead-letter messages from source") && index($0, "lab06.b.source")' <<< "$logs"
}

wait_warning() {
    local previous=$1 warnings current attempt
    for ((attempt = 1; attempt <= 30; attempt++)); do
        warnings=$(worker_warnings) || return
        current=$(awk 'NF { ++n } END { print n + 0 }' <<< "$warnings")
        if ((current > previous)); then
            printf 'worker_warning_count_before=%s after=%s\n' "$previous" "$current"
            printf '%s\n' "$warnings" | tail -n "$((current - previous))"
            return
        fi
        sleep 0.2
    done
    printf '未观测到本轮至少一次死信转发的无路由告警。\n' >&2
    return 1
}

run_group() {
    local group=$1 strategy=$2 sample before warnings warning_count
    printf 'group=%s dead_letter_strategy=%s\n' "$group" "$strategy"
    check_topology "$group" before
    sample=$(rejected_sample "$strategy")
    before=${sample##* }
    printf 'rejected_before %s\n' "$sample"
    if [[ "$group" == b ]]; then
        warnings=$(worker_warnings)
        warning_count=$(awk 'NF { ++n } END { print n + 0 }' <<< "$warnings")
    fi
    php experiment.php reject "$group" original
    wait_rejected "$strategy" "$before"
    if [[ "$group" == b ]]; then wait_warning "$warning_count"; fi
    php experiment.php before "$group"
    php experiment.php recover "$group"
    check_topology "$group" restored
    php experiment.php control "$group"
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
                check_runtime
                exit 0
            fi
            sleep 1
        done
        printf '%s\n' "$output" >&2
        compose logs --tail 30 rabbitmq >&2
        exit 1
        ;;
    seed)
        install_policy a at-most-once
        install_policy b at-least-once
        broker rabbitmqctl -q --formatter json list_policies -p "$vhost"
        check_topology a before
        check_topology b before
        ;;
    run)
        run_group a at_most_once
        run_group b at_least_once
        ;;
    reset)
        for group in a b; do
            php experiment.php reset "$group"
            broker rabbitmqctl clear_policy -p "$vhost" "lab06-$group"
        done
        ;;
    down)
        compose down --volumes </dev/null
        rm -rf -- "$data_dir"
        ;;
esac
