#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
DEFAULT_BOLT_CLI = (
    os.environ.get("BOLT_CLI_BINARY")
    or os.environ.get("BOLT_CLI_BIN")
    or shutil.which("bolt-cli")
    or ""
)
DEFAULT_DATASET = Path(os.environ.get("BOLT_CLI_DATASET", str(HERE / "hits.parquet")))
DEFAULT_CREATE_SQL = HERE / "create.sql"


def strip_clickbench_directives(sql: str) -> str:
    lines: list[str] = []
    for line in sql.splitlines():
        if line.lstrip().startswith("--"):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def render_query_sql(sql: str, *, create_sql_path: Path = DEFAULT_CREATE_SQL) -> str:
    query_sql = strip_clickbench_directives(sql)
    prelude = create_sql_path.read_text(encoding="utf-8").strip()
    if not prelude:
        return query_sql
    return f"{prelude}\n{query_sql}"


def build_command(cli_path: Path, dataset_path: Path, sql: str) -> list[str]:
    return [
        str(cli_path),
        "--format",
        "json",
        "--table",
        f"hits_raw={dataset_path}",
        sql,
    ]


def parse_response(stdout: str, stderr: str, exit_code: int) -> dict[str, Any]:
    try:
        parsed = json.loads(stdout)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    return {
        "status": "error",
        "category": "converter_gap",
        "planner": "bolt-cli",
        "message": stderr.strip() or stdout.strip() or f"bolt-cli exited with code {exit_code}",
        "diagnostics": [],
    }


def _append_raw_log(raw_log_path: Path, payload: dict[str, Any]) -> None:
    raw_log_path.parent.mkdir(parents=True, exist_ok=True)
    with raw_log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=True))
        handle.write("\n")


def execute_query(
    *,
    cli_path: Path,
    dataset_path: Path,
    sql: str,
    create_sql_path: Path = DEFAULT_CREATE_SQL,
    raw_log_path: Path | None = None,
    query_id: int | None = None,
    attempt: int | None = None,
) -> tuple[float | None, dict[str, Any]]:
    rendered_sql = render_query_sql(sql, create_sql_path=create_sql_path)
    command = build_command(cli_path, dataset_path, rendered_sql)
    started = time.perf_counter()
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    duration_seconds = round(time.perf_counter() - started, 3)
    response = parse_response(completed.stdout, completed.stderr, completed.returncode)
    seconds = duration_seconds if response.get("status") == "ok" else None

    if raw_log_path is not None:
        _append_raw_log(
            raw_log_path,
            {
                "attempt": attempt,
                "command": command,
                "dataset": str(dataset_path),
                "exit_code": completed.returncode,
                "query_id": query_id,
                "response": response,
                "seconds": seconds,
            },
        )

    return seconds, response


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run one ClickBench query through bolt-cli.")
    parser.add_argument("--bolt-cli", dest="bolt_cli", default=str(DEFAULT_BOLT_CLI))
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET))
    parser.add_argument("--create-sql", dest="create_sql", default=str(DEFAULT_CREATE_SQL))
    parser.add_argument("--query-id", type=int)
    parser.add_argument("--attempt", type=int)
    parser.add_argument("--raw-log")
    parser.add_argument("--time-only", action="store_true")
    return parser.parse_args()


def _validate_inputs(cli_path: Path, dataset_path: Path, create_sql_path: Path) -> None:
    if not cli_path.is_file():
        raise FileNotFoundError(f"bolt-cli binary not found: {cli_path}")
    if not os.access(cli_path, os.X_OK):
        raise PermissionError(f"bolt-cli binary is not executable: {cli_path}")
    if not dataset_path.is_file():
        raise FileNotFoundError(f"dataset not found: {dataset_path}")
    if not create_sql_path.is_file():
        raise FileNotFoundError(f"create.sql not found: {create_sql_path}")


def main() -> int:
    args = _parse_args()
    if not args.bolt_cli:
        print("bolt-cli binary not configured: set BOLT_CLI_BINARY or add bolt-cli to PATH", file=sys.stderr)
        return 1

    cli_path = Path(args.bolt_cli).resolve()
    dataset_path = Path(args.dataset).resolve()
    create_sql_path = Path(args.create_sql).resolve()
    raw_log_path = None if args.raw_log is None else Path(args.raw_log).resolve()

    try:
        _validate_inputs(cli_path, dataset_path, create_sql_path)
    except (FileNotFoundError, PermissionError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    sql = sys.stdin.read().strip()
    if not sql:
        print("no SQL provided on stdin", file=sys.stderr)
        return 1

    try:
        seconds, response = execute_query(
            cli_path=cli_path,
            dataset_path=dataset_path,
            sql=sql,
            create_sql_path=create_sql_path,
            raw_log_path=raw_log_path,
            query_id=args.query_id,
            attempt=args.attempt,
        )
    except OSError as exc:
        print(f"failed to invoke bolt-cli: {exc}", file=sys.stderr)
        return 1

    if args.time_only:
        if seconds is None:
            print("null")
        else:
            print(f"{seconds:.3f}")
        return 0

    print(json.dumps(response, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
