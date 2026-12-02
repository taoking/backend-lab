#!/bin/sh
set -eu

cd "$(dirname "$0")"
state=.lab-data
main_class=ThreadPoolSaturationLab

launch() {
    exec java -Xms64m -Xmx64m -XX:+UseG1GC -cp "$state/classes" "$main_class" "$@"
}

case "${1:-}" in
    up)
        mkdir -p "$state/classes"
        javac --release 21 -Xlint:all -Werror -d "$state/classes" "$main_class.java"
        launch --check
        ;;
    seed)
        printf '%s\n' 1 2 3 4 5 6 7 8 > "$state/tasks.txt"
        printf 'seed '
        wc -l < "$state/tasks.txt" | awk '{print "tasks=" $1}'
        ;;
    run)
        launch "$state/tasks.txt"
        ;;
    reset)
        rm -f "$state/tasks.txt"
        printf 'reset state=%s/tasks.txt cleared\n' "$state"
        ;;
    down)
        rm -rf "$state"
        printf 'down state=%s removed\n' "$state"
        ;;
    *)
        printf '用法: %s {up|seed|run|reset|down}\n' "$0" >&2
        exit 2
        ;;
esac
