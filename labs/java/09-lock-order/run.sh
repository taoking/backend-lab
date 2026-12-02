#!/bin/sh
set -eu

cd "$(dirname "$0")"
state=.lab-data
classes="$state/classes"
seed="$state/workers.txt"
java_dir=
if [ -n "${JAVA_HOME:-}" ]; then
    java_dir="$JAVA_HOME/bin/"
fi

unset JAVA_TOOL_OPTIONS JDK_JAVA_OPTIONS _JAVA_OPTIONS JDK_JAVAC_OPTIONS

control() {
    timeout -k 3s 60s "${java_dir}java" -cp "$classes" LockOrderControl "$@"
}

case "${1:-}" in
    up)
        mkdir -p "$classes"
        timeout -k 3s 30s "${java_dir}javac" --release 21 -Xlint:all -Werror -d "$classes" \
            LockOrderLab.java LockOrderControl.java
        control probe
        ;;
    seed)
        if [ ! -f "$classes/LockOrderLab.class" ]; then
            printf '请先运行 up。\n' >&2
            exit 2
        fi
        printf '%s\n' java09-worker-A java09-worker-B > "$seed"
        printf 'SEED file=%s workers=java09-worker-A,java09-worker-B\n' "$seed"
        ;;
    run)
        if [ ! -s "$seed" ]; then
            printf '请先运行 seed。\n' >&2
            exit 2
        fi
        control "$seed"
        ;;
    reset)
        rm -f "$seed"
        printf 'RESET seed=%s removed\n' "$seed"
        ;;
    down)
        rm -rf "$state"
        printf 'DOWN state=%s removed\n' "$state"
        ;;
    *)
        printf '用法：%s {up|seed|run|reset|down}\n' "$0" >&2
        exit 2
        ;;
esac
