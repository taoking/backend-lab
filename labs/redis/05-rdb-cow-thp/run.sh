#!/bin/sh
set -eu

experiment_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_dir=$(CDPATH= cd -- "$experiment_dir/../../.." && pwd)
data=$repo_dir/.lab-data/redis-05
inputs=$data/inputs
experiment=redis-05-rdb-cow-thp
project_label=com.docker.compose.project=lab-redis

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

compose() {
    docker compose -p lab-redis --file "$experiment_dir/compose.yaml" "$@" </dev/null
}

client() {
    compose run --rm --no-deps -T client "$@"
}

check_owner() {
    for dir in "$repo_dir/.lab-data" "$data" "$data/rdb" "$inputs"; do
        [ ! -L "$dir" ] || fail "实验目录包含符号链接：$dir"
    done
    if [ -e "$data" ]; then
        [ -f "$data/.owner" ] && [ "$(cat "$data/.owner")" = "$experiment_dir" ] ||
            fail "实验目录已有其他数据，无法接管。"
    fi

    containers=$(docker ps -aq --filter "label=$project_label")
    for id in $containers; do
        owner=$(docker inspect --type container --format '{{index .Config.Labels "org.backend-lab.experiment"}}|{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$id")
        [ "$owner" = "$experiment|$experiment_dir" ] || fail "lab-redis 容器 $id 属于其他实验或工作区。"
    done
    networks=$(docker network ls -q --filter "label=$project_label")
    for id in $networks; do
        owner=$(docker inspect --type network --format '{{index .Labels "org.backend-lab.experiment"}}' "$id")
        [ "$owner" = "$experiment" ] || fail "lab-redis 网络 $id 属于其他实验。"
    done
    volumes=$(docker volume ls -q --filter "label=$project_label")
    [ -z "$volumes" ] || fail "lab-redis 包含本题以外的 Docker 卷。"
}

prepare() {
    mkdir -p -- "$repo_dir/.lab-data"
    mkdir -- "$data"
    printf '%s\n' "$experiment_dir" > "$data/.owner"
    mkdir -- "$data/rdb" "$inputs"
}

start() {
    REDIS05_DISABLE_THP=$1 compose up -d --wait --wait-timeout 30 --force-recreate rdb
    client ping
}

run_arm() {
    arm=$1
    mode=$2
    coverage=$3
    printf '\n=== %s | disable-thp=%s | coverage=%s ===\n' "$arm" "$mode" "$coverage"
    compose stop rdb
    rm -f -- "$data/rdb/dump.rdb" "$data"/rdb/temp-*.rdb
    start "$mode"
    container=$(compose ps -q rdb)
    docker inspect --format 'container={{.Id}} image={{.Image}} created={{.Created}} memory={{.HostConfig.Memory}} nano_cpus={{.HostConfig.NanoCpus}}' "$container"
    log=$inputs/$arm.jsonl
    if client run "$arm" "$mode" "$coverage" > "$log"; then
        cat "$log"
    else
        cat "$log"
        return 1
    fi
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
        [ ! -e "$data" ] && [ -z "$containers$networks" ] || fail "本题尚有运行状态，请先 down。"
        prepare
        start yes
        printf '%s\n' fresh > "$data/phase"
        ;;
    seed)
        case "$phase" in fresh|reversed) ;; *) fail "预备输入前请执行 up 或 reset。" ;; esac
        client seed > "$inputs/input.json.tmp"
        mv -- "$inputs/input.json.tmp" "$inputs/input.json"
        printf '%s\n' "$phase-seeded" > "$data/phase"
        printf 'prepared deterministic Redis input for %s (%s bytes)\n' "$phase" "$(wc -c < "$inputs/input.json" | tr -d ' ')"
        ;;
    run)
        case "$phase" in fresh-seeded|reversed-seeded) ;; *) fail "运行矩阵前请执行 seed。" ;; esac
        printf '%s\n' running > "$data/phase"
        if [ "$phase" = fresh-seeded ]; then
            run_arm A-zero yes zero
            run_arm A-focused yes focused
            run_arm A-spread yes spread
            run_arm B-yes yes spread
            run_arm B-no no spread
        else
            run_arm A-spread yes spread
            run_arm A-focused yes focused
            run_arm A-zero yes zero
            run_arm B-no no spread
            run_arm B-yes yes spread
        fi
        client compare
        printf '%s\n' "$phase-done" > "$data/phase"
        ;;
    reset)
        [ "$phase" = fresh-seeded-done ] || fail "首轮完成后才能复位进入反序组。"
        client reset
        rm -f -- "$inputs/input.json" "$inputs"/*.jsonl
        printf '%s\n' reversed > "$data/phase"
        ;;
    down)
        compose down --volumes
        if [ -d "$data" ]; then
            rm -rf -- "$data"
        fi
        ;;
esac
