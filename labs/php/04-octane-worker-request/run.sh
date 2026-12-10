#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"

compose() {
    docker compose -p lab-php -f compose.yaml "$@"
}

case "${1:-}" in
    up)
        compose up -d --build
        python3 -u client.py ready
        ;;
    seed)
        compose exec -T octane sh -eu -c '
            cd /run/octane-lab
            if [ -f after-reset ]; then
                printf "%s\n" D E F > markers
            else
                printf "%s\n" A B C > markers
            fi
            printf "Seeded markers: "
            paste -sd " " markers
        '
        ;;
    run)
        markers=$(compose exec -T octane cat /run/octane-lab/markers)
        python3 -u client.py run "$markers"
        ;;
    reset)
        before=$(python3 -u client.py ready)
        printf 'Before reset %s\n' "$before"
        compose exec -T octane rr reset -o version=3 -o rpc.listen=tcp://127.0.0.1:6001 -s
        printf 'After reset '
        python3 -u client.py ready "$before"
        compose exec -T octane sh -eu -c 'cd /run/octane-lab; rm -f markers; touch after-reset'
        ;;
    down)
        compose down --volumes
        ;;
    *)
        echo '用法 ./run.sh up|seed|run|reset|down' >&2
        exit 2
        ;;
esac
