#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
data_dir="$(cd .. && pwd -P)/.lab-data/quorum-failover"
queue_majority=lab05_majority
queue_minority=lab05_minority
vhost=quorum-failover

compose() {
    docker compose -f compose.yaml -p lab-rabbitmq "$@"
}

check_project() {
    local containers container service source
    containers=$(docker ps -aq --filter label=com.docker.compose.project=lab-rabbitmq)
    for container in $containers; do
        service=$(docker inspect --format '{{index .Config.Labels "com.docker.compose.service"}}' "$container")
        source=$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/var/lib/rabbitmq"}}{{.Source}}{{end}}{{end}}' "$container")
        case "$service" in
            a|b|c) [[ "$source" == "$data_dir/$service" ]] && continue ;;
        esac
        printf '项目 lab-rabbitmq 正由其他实例使用，容器 %s，拒绝操作。\n' "$container" >&2
        return 1
    done
}

bounded() {
    python3 -c '
import os
import subprocess
import sys
import time

timeout = float(sys.argv[1])
started = time.monotonic()
try:
    completed = subprocess.run(sys.argv[2:], timeout=timeout)
except subprocess.TimeoutExpired:
    print("outer_deadline_seconds=" + sys.argv[1], file=sys.stderr)
    sys.exit(124)
if os.environ.get("HOLD_FAULT_WINDOW") == "1":
    time.sleep(max(0, timeout - (time.monotonic() - started)))
sys.exit(completed.returncode)
' "$@"
}

cluster_status() {
    bounded 6 docker compose -f compose.yaml -p lab-rabbitmq exec -T c \
        rabbitmqctl --timeout 4 cluster_status --formatter json </dev/null
}

running_nodes() {
    python3 -c '
import json
import sys

status = json.load(sys.stdin)
print(" ".join(sorted(status["running_nodes"])))
'
}

wait_nodes() {
    local expected=$1 output actual attempt
    for ((attempt = 1; attempt <= 25; attempt++)); do
        if output=$(cluster_status 2>&1) &&
            actual=$(printf '%s\n' "$output" | running_nodes) &&
            [[ "$actual" == "$expected" ]]; then
            printf 'running_nodes=%s\n' "$actual"
            return
        fi
        sleep 1
    done
    printf '未等到运行节点 %s，最后探测输出如下\n%s\n' "$expected" "$output" >&2
    return 1
}

queue_status() {
    local queue=$1
    bounded 6 docker compose -f compose.yaml -p lab-rabbitmq exec -T c \
        rabbitmq-queues --timeout 4 quorum_status "$queue" --vhost "$vhost" --formatter json </dev/null
}

queue_ready() {
    python3 -c '
import json
import re
import sys

allowed_leader, online_nodes = sys.argv[1:]
rows = json.load(sys.stdin)
leaders = [row["Node Name"] for row in rows if row["Raft State"] == "leader"]
voters = {row["Node Name"] for row in rows if row["Membership"] == "voter"}
sys.exit(not (len(leaders) == 1 and re.fullmatch(allowed_leader, leaders[0])
              and set(online_nodes.split()) <= voters))
' "$1" "$2"
}

wait_queue() {
    local queue=$1 leader_pattern=$2 online_nodes=$3 output attempt
    for ((attempt = 1; attempt <= 20; attempt++)); do
        if output=$(queue_status "$queue" 2>&1) &&
            printf '%s\n' "$output" | queue_ready "$leader_pattern" "$online_nodes"; then
            printf '%s\n' "$output"
            return
        fi
        sleep 1
    done
    printf '未等到队列 %s 的指定 Leader 与在线副本\n%s\n' "$queue" "$output" >&2
    return 1
}

instances() {
    local service id
    for service in a b c; do
        id=$(compose ps -aq "$service")
        [[ -n "$id" ]]
        printf 'node=%s ' "$service"
        docker inspect --format 'container_id={{.Id}} image_id={{.Image}}' "$id"
    done
}

init_cookie() {
    local node
    for node in a b c; do
        mkdir -p "$data_dir/$node"
        # 本地实验节点使用同一个 cookie。已有节点重启时沿用其文件。
        if [[ ! -e "$data_dir/$node/.erlang.cookie" ]]; then
            (umask 077; printf '%s' 'LAB05LOCALERLANGCOOKIE' > "$data_dir/$node/.erlang.cookie")
        fi
    done
}

seed_group() {
    local queue=$1
    wait_nodes 'rabbit@a rabbit@b rabbit@c'
    php experiment.php seed "$queue"
    wait_queue "$queue" 'rabbit@a' 'rabbit@a rabbit@b rabbit@c'
}

run_probe() {
    local operation=$1 queue=$2 trace=$3 code=0
    printf 'operation=%s window_seconds=10 endpoint=127.0.0.1:13656\n' "$operation"
    # 即便提早收到确认或拒绝，也保持节点状态直至完整观察窗口结束。
    HOLD_FAULT_WINDOW=1 bounded 10 php experiment.php "$operation" "$queue" >"$trace" 2>&1 || code=$?
    cat "$trace"
    if [[ "$code" != 0 && "$code" != 124 ]]; then
        return "$code"
    fi
    printf 'operation=%s process_exit=%s\n' "$operation" "$code"
}

run_group() {
    local queue=$1
    shift
    local before after publish_log get_log
    before=$(instances)
    printf 'queue=%s stopping_services=%s\n%s\n' "$queue" "$*" "$before"
    publish_log=$(mktemp "$data_dir/publish.XXXXXX")
    get_log=$(mktemp "$data_dir/get.XXXXXX")

    printf 'stop_initial_leader=a\n'
    compose stop -t 15 a </dev/null
    if [[ "$#" == 2 ]]; then
        compose stop -t 15 b </dev/null
        wait_nodes 'rabbit@c'
        printf 'queue_status_without_majority\n'
        queue_status "$queue" || printf 'queue_status_without_majority_exit=%s\n' "$?"
    else
        wait_nodes 'rabbit@b rabbit@c'
        wait_queue "$queue" 'rabbit@[bc]' 'rabbit@b rabbit@c'
    fi

    run_probe fault-publish "$queue" "$publish_log"
    run_probe fault-get "$queue" "$get_log"
    # 两个探针进程均已退出，随后才恢复原有容器、节点和磁盘。
    printf 'restore_services=%s\n' "$*"
    compose start "$@" </dev/null
    wait_nodes 'rabbit@a rabbit@b rabbit@c'
    wait_queue "$queue" 'rabbit@[abc]' 'rabbit@a rabbit@b rabbit@c'
    after=$(instances)
    printf '%s\n' "$after"
    [[ "$after" == "$before" ]]
    php experiment.php recover "$queue" "$publish_log" "$get_log"
    rm -- "$publish_log" "$get_log"
}

case "${1:-}" in
    up|seed|run|reset|down) check_project ;;
    *)
        printf '用法 %s {up|seed|run|reset|down}\n' "$0" >&2
        exit 2 ;;
esac

case "$1" in
    up)
        composer install --no-interaction --no-progress </dev/null
        init_cookie
        # 先用 C 建立集群入口，再让 A、B 加入，避免首次集群形成竞态。
        compose up -d c </dev/null
        if [[ "$(compose ps --status running --services | wc -l | tr -d ' ')" == 1 ]]; then
            wait_nodes 'rabbit@c'
        fi
        compose up -d </dev/null
        wait_nodes 'rabbit@a rabbit@b rabbit@c'
        bounded 12 php experiment.php readiness
        instances
        ;;
    seed) seed_group "$queue_majority" ;;
    run)
        run_group "$queue_majority" a
        seed_group "$queue_minority"
        run_group "$queue_minority" a b
        ;;
    reset)
        wait_nodes 'rabbit@a rabbit@b rabbit@c'
        php experiment.php reset
        instances
        ;;
    down)
        compose down --volumes </dev/null
        rm -rf -- "$data_dir"
        ;;
esac
