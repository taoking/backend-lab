#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"

compose() {
    docker compose -p lab-php -f compose.yaml "$@"
}

case "${1:-}" in
    up)
        compose up -d --build
        # 通过实际使用的 Laravel Predis 连接检查 Redis。
        for attempt in $(seq 1 40); do
            if compose exec -T queue php experiment.php ready < /dev/null; then
                exit 0
            fi
            sleep 0.25
        done
        echo 'Laravel Predis 就绪探针失败' >&2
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
