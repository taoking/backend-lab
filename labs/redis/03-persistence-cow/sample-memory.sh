#!/bin/sh
set -eu

exec > "/telemetry/$1.memory"

# /proc/uptime has the same boot-time reference as the client's CLOCK_BOOTTIME.
while [ -f "/telemetry/$1.active" ]; do
    read -r seconds _ < /proc/uptime
    read -r current < /sys/fs/cgroup/memory.current
    anon=0
    file=0
    while read -r field value; do
        case "$field" in
            anon) anon=$value ;;
            file) file=$value ;;
        esac
    done < /sys/fs/cgroup/memory.stat
    printf '%s %s %s %s\n' "$seconds" "$current" "$anon" "$file"
    sleep 0.05
done
