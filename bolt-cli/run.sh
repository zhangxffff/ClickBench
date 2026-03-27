#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

TRIES="${TRIES:-3}"
RAW_LOG_PATH="${RAW_LOG_PATH:-$ROOT_DIR/bolt-cli.raw.jsonl}"
RESULT_CSV_PATH="${RESULT_CSV_PATH:-$ROOT_DIR/result.csv}"

: > "$RAW_LOG_PATH"
: > "$RESULT_CSV_PATH"

query_num=1
while IFS= read -r query; do
    if [[ -z "$query" ]]; then
        continue
    fi

    sync
    echo 3 | sudo tee /proc/sys/vm/drop_caches > /dev/null

    printf "["
    for i in $(seq 1 "$TRIES"); do
        res="$(printf "%s\n" "$query" | python3 query.py --time-only --query-id "$query_num" --attempt "$i" --raw-log "$RAW_LOG_PATH")"
        printf "%s" "$res"
        if [[ "$i" != "$TRIES" ]]; then
            printf ", "
        fi
        printf "%s,%s,%s\n" "$query_num" "$i" "$res" >> "$RESULT_CSV_PATH"
    done
    printf "],\n"

    query_num=$((query_num + 1))
done < queries.sql
