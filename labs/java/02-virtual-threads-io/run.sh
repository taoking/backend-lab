#!/bin/sh
set -eu

cd "$(dirname "$0")"
state=$(pwd -P)/.lab-data
port=13520
jdk=${JAVA_HOME:-$(/usr/libexec/java_home -v 21)}

launch() {
    exec "$jdk/bin/java" -Xms64m -Xmx128m -XX:+UseG1GC -XX:ActiveProcessorCount=4 \
        -Djdk.virtualThreadScheduler.parallelism=4 -Djdk.virtualThreadScheduler.maxPoolSize=4 \
        -cp "$state/classes" "$@"
}

jvm() {
    (launch "$@")
}

server_pid() {
    test -f "$state/server.pid" && IFS= read -r pid < "$state/server.pid" || return 1
    case "${pid:-}" in
        ''|*[!0-9]*) return 1 ;;
    esac
    command_line=$(ps -p "$pid" -o command= 2>/dev/null) || return 1
    case "$command_line" in
        *"$state/classes VirtualThreadIo server $port") return 0 ;;
        *) return 1 ;;
    esac
}

stop_server() {
    if ! server_pid; then
        return 0
    fi
    kill "$pid"
    attempts=0
    while server_pid; do
        attempts=$((attempts + 1))
        if [ "$attempts" -ge 50 ]; then
            echo "server still running: $pid" >&2
            return 1
        fi
        sleep 0.1
    done
    printf 'STOPPED server_pid=%s\n' "$pid"
}

require_server() {
    if ! server_pid; then
        echo 'downstream unavailable, run ./run.sh up' >&2
        return 1
    fi
}

case "${1:-}" in
    up)
        if server_pid; then
            jvm VirtualThreadIo probe "$port"
            exit
        fi
        mkdir -p "$state/classes"
        "$jdk/bin/javac" --release 21 -Xlint:all -Werror -d "$state/classes" VirtualThreadIo.java PinningProbe.java
        # 让 pid 文件记录 Java 本身，异常收尾仅终止本目录启动的下游。
        (launch VirtualThreadIo server "$port") </dev/null > "$state/server.log" 2>&1 &
        printf '%s\n' "$!" > "$state/server.pid"
        trap 'stop_server' EXIT
        trap 'exit 130' HUP INT TERM
        # 先等这个 JVM 的绑定证据再探针，避免误使用已占用端口上的其他服务。
        attempts=0
        while ! grep -q '^LISTEN ' "$state/server.log"; do
            attempts=$((attempts + 1))
            if [ "$attempts" -ge 50 ] || ! kill -0 "$!" 2>/dev/null; then
                cat "$state/server.log" >&2
                exit 1
            fi
            sleep 0.1
        done
        cat "$state/server.log"
        jvm VirtualThreadIo probe "$port"
        trap - EXIT HUP INT TERM
        ;;
    seed)
        require_server
        printf '%s\n' '16 128 4' > "$state/workload.txt"
        printf 'SEED low=16 high=128 formal_waves=4\n'
        ;;
    run)
        require_server
        IFS=' ' read -r low high waves < "$state/workload.txt"
        printf 'RUN server_pid=%s low=%s high=%s formal_waves=%s\n' "$pid" "$low" "$high" "$waves"
        printf 'OS_SAMPLER command="/bin/ps -M -o pid= -p CLIENT_PID" delay_ms=20\n'
        jvm VirtualThreadIo client "$port" platform "$low" "$waves"
        jvm VirtualThreadIo client "$port" virtual "$low" "$waves"
        jvm VirtualThreadIo client "$port" virtual "$high" "$waves"
        jvm VirtualThreadIo client "$port" platform "$high" "$waves"
        jvm PinningProbe baseline "$state/baseline.jfr"
        jvm PinningProbe monitor "$state/monitor.jfr"
        ;;
    reset)
        require_server
        jvm VirtualThreadIo reset "$port"
        rm -f "$state/workload.txt" "$state/baseline.jfr" "$state/monitor.jfr"
        printf 'RESET seed_and_recordings_removed\n'
        ;;
    down)
        stop_server
        rm -rf "$state"
        printf 'DOWN state=.lab-data removed\n'
        ;;
    *)
        printf '用法: %s {up|seed|run|reset|down}\n' "$0" >&2
        exit 2
        ;;
esac
