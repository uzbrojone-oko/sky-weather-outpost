#!/usr/bin/env bash

set -u

runtime_dir="$(mktemp -d "${TMPDIR:-/tmp}/swo-rtl433.XXXXXX")" || exit 1
fifo="$runtime_dir/frames.jsonl"
outpost_bin="${OUTPOST_BIN:-/home/dev/sky-weather-outpost/.venv/bin/outpost}"
producer_pid=0
consumer_pid=0
stopping=0

cleanup() {
    if (( producer_pid > 0 )); then
        kill "$producer_pid" 2>/dev/null || true
        wait "$producer_pid" 2>/dev/null || true
    fi
    if (( consumer_pid > 0 )); then
        kill "$consumer_pid" 2>/dev/null || true
        wait "$consumer_pid" 2>/dev/null || true
    fi
    rm -rf "$runtime_dir"
}

stop_pipeline() {
    stopping=1
    if (( producer_pid > 0 )); then
        kill "$producer_pid" 2>/dev/null || true
    fi
    if (( consumer_pid > 0 )); then
        kill "$consumer_pid" 2>/dev/null || true
    fi
}

trap cleanup EXIT
trap stop_pipeline INT TERM
mkfifo "$fifo" || exit 1

# Either child exiting ends the supervisor, so systemd restarts both ends of
# the stream instead of leaving rtl_433 alive with no ingest reader.
"$outpost_bin" rtl433 ingest < "$fifo" &
consumer_pid=$!
/usr/local/bin/rtl_433 -F json > "$fifo" &
producer_pid=$!

wait -n "$producer_pid" "$consumer_pid"
pipeline_status=$?
if (( stopping )); then
    exit 0
fi

echo "RTL-433 ingestion pipeline stopped (status $pipeline_status); systemd will restart it" >&2
exit 1
