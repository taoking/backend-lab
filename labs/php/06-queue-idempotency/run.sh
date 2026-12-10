#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"

compose() {
    docker compose -p lab-php -f compose.yaml "$@"
}

case "${1:-}" in
    up)
        compose up -d --build
        # 使用 worker 的 Predis 和 PDO 应用连接探测 Redis 及已完成初始化的表。
        for attempt in $(seq 1 60); do
            if readiness=$(compose exec -T queue php experiment.php ready < /dev/null 2>&1); then
                printf '%s\n' "$readiness"
                exit 0
            fi
            sleep 1
        done
        printf '%s\n' "$readiness" >&2
        exit 1
        ;;
    seed|run|reset)
        compose exec -T queue php experiment.php "$1" < /dev/null
        ;;
    down)
        compose down --volumes
        ;;
    *)
        echo '用法 ./run.sh up|seed|run|reset|down' >&2
        exit 2
        ;;
esac
