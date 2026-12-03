#!/bin/sh
set -eu

experiment_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_dir=$(CDPATH= cd -- "$experiment_dir/../../.." && pwd)
data_root=$repo_dir/.lab-data/redis-03
telemetry=$data_root/telemetry
experiment=redis-03-persistence-cow
project_label=com.docker.compose.project=lab-redis

compose() {
    docker compose --file "$experiment_dir/compose.yaml" "$@" </dev/null
}

client() {
    compose run --rm --no-deps -T client "$@"
}

check_owner() {
    [ ! -L "$repo_dir/.lab-data" ] && [ ! -L "$data_root" ] || {
        printf '拒绝使用链接形式的实验目录。\n' >&2
        exit 1
    }
    for id in $(docker ps -aq --filter "label=$project_label"); do
        owner=$(docker inspect --type container --format '{{index .Config.Labels "org.backend-lab.experiment"}}|{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$id")
        [ "$owner" = "$experiment|$experiment_dir" ] || {
            printf 'lab-redis 容器 %s 属于其他实验或目录。\n' "$id" >&2
            exit 1
        }
    done
    for id in $(docker network ls -q --filter "label=$project_label"); do
        owner=$(docker inspect --type network --format '{{index .Labels "org.backend-lab.experiment"}}' "$id")
        [ "$owner" = "$experiment" ] || {
            printf 'lab-redis 网络 %s 属于其他实验。\n' "$id" >&2
            exit 1
        }
    done
    if [ -e "$data_root" ]; then
        [ -f "$data_root/.owner" ] && [ "$(cat "$data_root/.owner")" = "$experiment_dir" ] || {
            printf '实验目录已有其他数据，拒绝接管。\n' >&2
            exit 1
        }
    fi
}

prepare_data() {
    if [ ! -d "$data_root" ]; then
        mkdir -p "$repo_dir/.lab-data"
        mkdir "$data_root"
        printf '%s\n' "$experiment_dir" > "$data_root/.owner"
        mkdir "$data_root/rdb" "$data_root/aof" "$telemetry"
    fi
}

stop_sample() {
    if [ -n "${sampler_pid-}" ]; then
        rm -f "$telemetry/$sample_mode.active"
        wait "$sampler_pid"
        sampler_pid=
    fi
}

run_cow() {
    sample_mode=$1
    sample_path=$telemetry/$sample_mode.memory
    : > "$sample_path"
    : > "$telemetry/$sample_mode.active"
    compose exec -T "$sample_mode" sh /lab/sample-memory.sh "$sample_mode" &
    sampler_pid=$!
    attempts=0
    while [ ! -s "$sample_path" ]; do
        attempts=$((attempts + 1))
        if ! kill -0 "$sampler_pid" 2>/dev/null || [ "$attempts" -ge 100 ]; then
            printf '等待 cgroup 采样超时。\n' >&2
            return 1
        fi
        sleep 0.05
    done
    output=$telemetry/$sample_mode.cow.jsonl
    # Close both producers before opening the shared files in a new client.
    if client cow "$sample_mode" > "$output"; then
        cat "$output"
    else
        cat "$output"
        return 1
    fi
    stop_sample
    client cgroup "$sample_mode"
}

files() {
    # Read only this mode's root; the AOF manifest names the active base and increments.
    compose exec -T "$1" sh -c '
        find /data -type f -exec wc -c {} \;
        if [ -f /data/appendonlydir/appendonly.aof.manifest ]; then
            cat /data/appendonlydir/appendonly.aof.manifest
        fi
        if [ -f /data/dump.rdb ]; then
            sha256sum /data/dump.rdb
        fi
    '
}

[ "$#" -eq 1 ] || exit 64
case "$1" in
    up|seed|run|reset|down|status) ;;
    *) printf '用法：%s {up|seed|run|reset|down|status}\n' "$0" >&2; exit 64 ;;
esac

check_owner
case "$1" in
    up)
        prepare_data
        compose up -d --wait rdb aof
        client ping rdb
        client ping aof
        ;;
    seed|reset|status)
        for mode in rdb aof; do client "$1" "$mode"; done
        ;;
    run)
        trap 'stop_sample' EXIT
        trap 'exit 130' INT
        trap 'exit 143' TERM
        for mode in rdb aof; do
            client fork "$mode"
            run_cow "$mode"
            before=$(client id "$mode")
            client recovery_prepare "$mode"
            printf '%s files_before_restart\n' "$mode"
            before_files=$(files "$mode")
            printf '%s\n' "$before_files"
            # save "" suppresses an automatic RDB snapshot on the orderly SIGTERM.
            compose restart "$mode"
            client recovery_verify "$mode" "$before"
            printf '%s files_after_restart\n' "$mode"
            after_files=$(files "$mode")
            printf '%s\n' "$after_files"
            if [ "$mode" = rdb ]; then
                [ "$before_files" = "$after_files" ] || {
                    printf '重启期间 RDB 文件发生变化。\n' >&2
                    exit 1
                }
            fi
        done
        ;;
    down)
        compose down --volumes
        if [ -d "$data_root" ]; then
            rm -rf -- "$data_root"
        fi
        ;;
esac
