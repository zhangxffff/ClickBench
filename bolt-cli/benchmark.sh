#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

BOLT_CLI_BINARY="${BOLT_CLI_BINARY:-${BOLT_CLI_BIN:-}}"
DEFAULT_DATASET="$ROOT_DIR/hits.parquet"
BOLT_CLI_DATASET="${BOLT_CLI_DATASET:-$DEFAULT_DATASET}"

if [[ -z "$BOLT_CLI_BINARY" ]]; then
    if command -v bolt-cli > /dev/null 2>&1; then
        BOLT_CLI_BINARY="$(command -v bolt-cli)"
    else
        echo "bolt-cli binary not configured: set BOLT_CLI_BINARY or add bolt-cli to PATH" >&2
        exit 1
    fi
fi

if [[ ! -f "$BOLT_CLI_BINARY" ]]; then
    echo "bolt-cli binary not found: $BOLT_CLI_BINARY" >&2
    exit 1
fi

if [[ ! -x "$BOLT_CLI_BINARY" ]]; then
    echo "bolt-cli binary is not executable: $BOLT_CLI_BINARY" >&2
    exit 1
fi

echo "Using bolt-cli binary: $BOLT_CLI_BINARY"
echo "Using dataset: $BOLT_CLI_DATASET"

if [[ ! -f "$BOLT_CLI_DATASET" ]]; then
    if [[ "$BOLT_CLI_DATASET" != "$DEFAULT_DATASET" ]]; then
        echo "dataset not found: $BOLT_CLI_DATASET" >&2
        exit 1
    fi

    echo "Download benchmark target data, single file"
    wget --continue --progress=dot:giga "https://datasets.clickhouse.com/hits_compatible/hits.parquet"
fi

echo "Load time: 0"

echo "Run benchmarks"
BOLT_CLI_BINARY="$BOLT_CLI_BINARY" BOLT_CLI_DATASET="$BOLT_CLI_DATASET" ./run.sh

echo "Data size: $(wc -c < "$BOLT_CLI_DATASET")"
