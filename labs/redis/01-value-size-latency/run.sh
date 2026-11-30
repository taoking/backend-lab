#!/bin/sh
set -eu

experiment_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
compose() {
    docker compose --project-name lab-redis --file "$experiment_dir/../_env/compose.yaml" "$@"
}

client() {
    compose run --rm --no-deps -T client "$@"
}

if [ "$#" -eq 1 ]; then
    case "$1" in
        up)
            compose up -d --wait redis
            client ping
            exit
            ;;
        seed|reset|status)
            client "$1"
            exit
            ;;
        run)
            client run 800
            exit
            ;;
        down)
            compose down --volumes
            exit
            ;;
    esac
elif [ "$#" -eq 2 ] && [ "$1" = run ] && [ "$2" = 400 ]; then
    client run 400
    exit
fi

printf '用法：%s {up|seed|status|run [400]|reset|down}\n' "$0" >&2
exit 64
