#!/bin/sh
set -eu

experiment_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_label=com.docker.compose.project=lab-redis
experiment=redis-02-eviction-policy

compose() {
    docker compose --file "$experiment_dir/compose.yaml" "$@"
}

client() {
    compose run --rm --no-deps -T client "$@"
}

check_owner() {
    # Redis 01 shares this project name and port. Refuse to reuse its resources.
    containers=$(docker ps -aq --filter "label=$project_label")
    networks=$(docker network ls -q --filter "label=$project_label")
    for id in $containers; do
        owner=$(docker inspect --type container --format '{{index .Config.Labels "org.backend-lab.experiment"}}' "$id")
        if [ "$owner" != "$experiment" ]; then
            printf 'lab-redis 容器 %s 属于其他实验。\n' "$id" >&2
            exit 1
        fi
    done
    for id in $networks; do
        owner=$(docker inspect --type network --format '{{index .Labels "org.backend-lab.experiment"}}' "$id")
        if [ "$owner" != "$experiment" ]; then
            printf 'lab-redis 网络 %s 属于其他实验。\n' "$id" >&2
            exit 1
        fi
    done
}

case "${1-}" in
    up|seed|reset|status|down)
        [ "$#" -eq 1 ] || exit 64
        ;;
    run)
        [ "$#" -eq 1 ] || { [ "$#" -eq 2 ] && [ "$2" = reverse ]; } || exit 64
        ;;
    *)
        printf '用法：%s {up|seed|run [reverse]|reset|status|down}\n' "$0" >&2
        exit 64
        ;;
esac

check_owner
case "$1" in
    up)
        compose up -d --wait redis
        client ping
        ;;
    seed|reset|status|run)
        client "$@"
        ;;
    down)
        compose down --volumes
        ;;
esac
