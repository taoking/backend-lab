#!/bin/sh
set -eu

experiment_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_dir=$(CDPATH= cd -- "$experiment_dir/../../.." && pwd)
data=$repo_dir/.lab-data/redis-06
experiment=redis-06-sentinel-failover
project_label=com.docker.compose.project=lab-redis
export REDIS06_EXPERIMENT_DIR="$experiment_dir"

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

compose() {
    docker compose -p lab-redis --file "$experiment_dir/compose.yaml" "$@" </dev/null
}

client() {
    compose exec -T client php /lab/experiment.php "$@"
}

check_owner() {
    for dir in "$repo_dir/.lab-data" "$data"; do
        [ ! -L "$dir" ] || fail "实验目录包含符号链接：$dir"
    done
    if [ -e "$data" ]; then
        [ -f "$data/.owner" ] && [ "$(cat "$data/.owner")" = "$experiment_dir" ] ||
            fail '实验数据目录属于其他工作区。'
    fi

    containers=$(docker ps -aq --filter "label=$project_label")
    for id in $containers; do
        owner=$(docker inspect --type container --format '{{index .Config.Labels "org.backend-lab.experiment"}}|{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$id")
        [ "$owner" = "$experiment|$experiment_dir" ] || fail "lab-redis 容器 $id 属于其他实验或工作区。"
    done
    networks=$(docker network ls -q --filter "label=$project_label")
    for id in $networks; do
        owner=$(docker inspect --type network --format '{{index .Labels "org.backend-lab.experiment"}}|{{index .Labels "org.backend-lab.worktree"}}' "$id")
        [ "$owner" = "$experiment|$experiment_dir" ] || fail "lab-redis 网络 $id 属于其他实验或工作区。"
    done
    volumes=$(docker volume ls -q --filter "label=$project_label")
    [ -z "$volumes" ] || fail 'lab-redis 有本题以外的 Docker 卷。'
}

restore_topology() {
    # Restart the original instances so tmpfs empties and Sentinel reloads its
    # initial config. The network, client, and saved observations are preserved.
    compose stop --timeout 2 sentinel1 sentinel2 sentinel3 replica relay primary
    compose start primary relay replica sentinel1 sentinel2 sentinel3
    client ready
}

snapshot_containers() {
    for service in primary replica relay sentinel1 sentinel2 sentinel3 client; do
        id=$(compose ps -aq "$service")
        docker inspect --type container --format             "$service container={{.Id}} image={{.Image}} started={{.State.StartedAt}} memory={{.HostConfig.Memory}} nano_cpus={{.HostConfig.NanoCpus}} port_bindings={{json .HostConfig.PortBindings}}" "$id"
    done
}

terminate_primary() {
    kill_dir=$1
    kill_id=$2
    tries=0
    while [ ! -f "$kill_dir/armed.json" ]; do
        [ "$tries" -lt 600 ] || fail '控制器未收到目标写入锚，跳过终止旧主。'
        tries=$((tries + 1))
        sleep 0.025
    done
    printf 'controller_anchor '
    cat "$kill_dir/armed.json"
    sleep 2
    printf 'controller_signal=SIGKILL old_primary=%s\n' "$kill_id"
    docker kill --signal KILL "$kill_id" || return 1
    docker inspect --type container --format '{{json .State}}' "$kill_id" > "$kill_dir/exit.tmp" || return 1
    mv -- "$kill_dir/exit.tmp" "$kill_dir/exit.json"
    cat "$kill_dir/exit.json"
}

print_service_logs() {
    for log_service in primary replica relay sentinel1 sentinel2 sentinel3; do
        log_id=$(compose ps -aq "$log_service")
        log_since=$(docker inspect --type container --format '{{.State.StartedAt}}' "$log_id")
        compose logs --no-color --timestamps --since "$log_since" "$log_service"
    done
}

run_arm() {
    arm="$round-$1-$2"
    link=$1
    mode=$2
    arm_dir="$data/$arm"
    mkdir -- "$arm_dir"
    printf '\n=== %s ===\n' "$arm"
    snapshot_containers
    if [ "$link" = blocked ]; then
        relay_id=$(compose ps -q relay)
        printf 'controller_signal=SIGKILL replication_relay=%s\n' "$relay_id"
        docker kill --signal KILL "$relay_id"
        docker inspect --type container --format '{{json .State}}' "$relay_id"
    fi

    primary_id=$(compose ps -q primary)
    terminate_primary "$arm_dir" "$primary_id" > "$arm_dir/controller.txt" 2>&1 &
    controller_pid=$!
    status=0
    client run "$arm" "$link" "$mode" || status=1
    wait "$controller_pid" || status=1
    cat "$arm_dir/controller.txt"
    print_service_logs
    return "$status"
}

[ "$#" -eq 1 ] || fail "用法：$0 {up|seed|run|reset|down}"
case "$1" in up|seed|run|reset|down) ;; *) fail "未知入口：$1" ;; esac
check_owner
phase=
if [ -f "$data/phase" ]; then
    phase=$(cat "$data/phase")
fi
case "$1" in
    up)
        [ ! -e "$data" ] && [ -z "$containers$networks" ] || fail '本题尚有运行状态，请先 down。'
        mkdir -p -- "$repo_dir/.lab-data"
        mkdir -- "$data"
        printf '%s\n' "$experiment_dir" > "$data/.owner"
        compose up -d
        client ready
        printf '%s\n' fresh > "$data/phase"
        ;;
    seed)
        case "$phase" in fresh|reversed) ;; *) fail '播种前请执行 up 或 reset。' ;; esac
        client seed
        printf '%s\n' "$phase-seeded" > "$data/phase"
        ;;
    run)
        case "$phase" in
            fresh-seeded)
                round=fresh
                arms='clear:set clear:wait blocked:set blocked:wait'
                ;;
            reversed-seeded)
                round=reversed
                arms='blocked:wait blocked:set clear:wait clear:set'
                ;;
            *) fail '运行矩阵前请执行 seed。' ;;
        esac
        printf '%s\n' running > "$data/phase"
        restore=no
        for cell in $arms; do
            if [ "$restore" = yes ]; then
                restore_topology
                client seed
            fi
            run_arm "${cell%:*}" "${cell#*:}"
            restore=yes
        done
        printf '%s\n' "$round-done" > "$data/phase"
        ;;
    reset)
        [ "$phase" = fresh-done ] || fail '正序矩阵完成后才能复位进入反序矩阵。'
        restore_topology
        printf '%s\n' reversed > "$data/phase"
        ;;
    down)
        compose down --volumes
        if [ -d "$data" ]; then
            rm -rf -- "$data"
        fi
        ;;
esac
