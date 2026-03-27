from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import query  # type: ignore  # noqa: E402


class BoltCliQueryTest(unittest.TestCase):
    @staticmethod
    def _make_executable(path: Path) -> None:
        path.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        path.chmod(path.stat().st_mode | 0o111)

    def test_strip_clickbench_directives_removes_comment_lines(self) -> None:
        sql = "-- set datafusion.execution.parquet.binary_as_string = true\nSELECT COUNT(*) FROM hits;\n-- trailing"

        stripped = query.strip_clickbench_directives(sql)

        self.assertEqual("SELECT COUNT(*) FROM hits;", stripped)

    def test_render_query_prefixes_create_sql_prelude(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            create_sql = base / "create.sql"
            create_sql.write_text("WITH hits AS (\n  SELECT * FROM hits_raw\n)\n", encoding="utf-8")

            rendered = query.render_query_sql(
                'SELECT "UserID" FROM hits;',
                create_sql_path=create_sql,
            )

        self.assertEqual(
            'WITH hits AS (\n  SELECT * FROM hits_raw\n)\nSELECT "UserID" FROM hits;',
            rendered,
        )

    def test_build_command_uses_explicit_table_binding(self) -> None:
        command = query.build_command(
            cli_path=Path("/tmp/bolt-cli"),
            dataset_path=Path("/tmp/hits.parquet"),
            sql='SELECT COUNT(*) FROM hits;',
        )

        self.assertEqual(
            [
                "/tmp/bolt-cli",
                "--format",
                "json",
                "--table",
                "hits_raw=/tmp/hits.parquet",
                "SELECT COUNT(*) FROM hits;",
            ],
            command,
        )

    def test_parse_response_returns_json_payload_when_valid(self) -> None:
        payload = {"status": "ok", "rows": ["{1}"], "message": "ok"}

        parsed = query.parse_response(json.dumps(payload), "", 0)

        self.assertEqual(payload, parsed)

    def test_parse_response_synthesizes_error_for_non_json_output(self) -> None:
        parsed = query.parse_response("", "segmentation fault", 139)

        self.assertEqual("error", parsed["status"])
        self.assertEqual("converter_gap", parsed["category"])
        self.assertEqual("bolt-cli", parsed["planner"])
        self.assertIn("segmentation fault", parsed["message"])

    def test_execute_query_returns_timing_for_ok_status(self) -> None:
        completed = mock.Mock(returncode=0, stdout='{"status":"ok","rows":["{1}"]}', stderr="")
        timer_values = [10.0, 10.125]
        raw_log = Path(tempfile.gettempdir()) / "bolt-cli-query-ok.jsonl"
        if raw_log.exists():
            raw_log.unlink()

        with mock.patch.object(query.subprocess, "run", return_value=completed) as run_mock:
            with mock.patch.object(query.time, "perf_counter", side_effect=timer_values):
                seconds, response = query.execute_query(
                    cli_path=Path("/tmp/bolt-cli"),
                    dataset_path=Path("/tmp/hits.parquet"),
                    sql="SELECT 1;",
                    raw_log_path=raw_log,
                    query_id=1,
                    attempt=2,
                )

        self.assertEqual(0.125, seconds)
        self.assertEqual("ok", response["status"])
        run_mock.assert_called_once()
        self.assertTrue(raw_log.exists())

    def test_execute_query_returns_none_for_engine_error_status(self) -> None:
        completed = mock.Mock(
            returncode=1,
            stdout='{"status":"error","category":"runtime_error","message":"unsupported"}',
            stderr="",
        )

        with mock.patch.object(query.subprocess, "run", return_value=completed):
            with mock.patch.object(query.time, "perf_counter", side_effect=[1.0, 1.5]):
                seconds, response = query.execute_query(
                    cli_path=Path("/tmp/bolt-cli"),
                    dataset_path=Path("/tmp/hits.parquet"),
                    sql="SELECT 1;",
                )

        self.assertIsNone(seconds)
        self.assertEqual("error", response["status"])
        self.assertEqual("runtime_error", response["category"])

    def test_main_time_only_prints_numeric_for_success(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            cli_path = base / "bolt-cli"
            dataset_path = base / "hits.parquet"
            create_sql = base / "create.sql"
            self._make_executable(cli_path)
            dataset_path.write_text("dataset", encoding="utf-8")
            create_sql.write_text("WITH hits AS (\n  SELECT * FROM hits_raw\n)\n", encoding="utf-8")

            stdout = io.StringIO()
            stderr = io.StringIO()
            with mock.patch.object(
                sys,
                "argv",
                [
                    "query.py",
                    "--time-only",
                    "--bolt-cli",
                    str(cli_path),
                    "--dataset",
                    str(dataset_path),
                    "--create-sql",
                    str(create_sql),
                ],
            ):
                with mock.patch.object(sys, "stdin", io.StringIO("SELECT 1;")):
                    with mock.patch.object(query, "execute_query", return_value=(0.125, {"status": "ok"})):
                        with mock.patch("sys.stdout", stdout), mock.patch("sys.stderr", stderr):
                            exit_code = query.main()

        self.assertEqual(0, exit_code)
        self.assertEqual("0.125\n", stdout.getvalue())
        self.assertEqual("", stderr.getvalue())

    def test_main_time_only_prints_null_for_engine_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            cli_path = base / "bolt-cli"
            dataset_path = base / "hits.parquet"
            create_sql = base / "create.sql"
            self._make_executable(cli_path)
            dataset_path.write_text("dataset", encoding="utf-8")
            create_sql.write_text("WITH hits AS (\n  SELECT * FROM hits_raw\n)\n", encoding="utf-8")

            stdout = io.StringIO()
            stderr = io.StringIO()
            with mock.patch.object(
                sys,
                "argv",
                [
                    "query.py",
                    "--time-only",
                    "--bolt-cli",
                    str(cli_path),
                    "--dataset",
                    str(dataset_path),
                    "--create-sql",
                    str(create_sql),
                ],
            ):
                with mock.patch.object(sys, "stdin", io.StringIO("SELECT 1;")):
                    with mock.patch.object(query, "execute_query", return_value=(None, {"status": "error"})):
                        with mock.patch("sys.stdout", stdout), mock.patch("sys.stderr", stderr):
                            exit_code = query.main()

        self.assertEqual(0, exit_code)
        self.assertEqual("null\n", stdout.getvalue())
        self.assertEqual("", stderr.getvalue())

    def test_main_returns_error_when_dataset_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            cli_path = base / "bolt-cli"
            dataset_path = base / "missing.parquet"
            create_sql = base / "create.sql"
            self._make_executable(cli_path)
            create_sql.write_text("WITH hits AS (\n  SELECT * FROM hits_raw\n)\n", encoding="utf-8")

            stdout = io.StringIO()
            stderr = io.StringIO()
            with mock.patch.object(
                sys,
                "argv",
                [
                    "query.py",
                    "--bolt-cli",
                    str(cli_path),
                    "--dataset",
                    str(dataset_path),
                    "--create-sql",
                    str(create_sql),
                ],
            ):
                with mock.patch.object(sys, "stdin", io.StringIO("SELECT 1;")):
                    with mock.patch("sys.stdout", stdout), mock.patch("sys.stderr", stderr):
                        exit_code = query.main()

        self.assertEqual(1, exit_code)
        self.assertEqual("", stdout.getvalue())
        self.assertIn("dataset not found", stderr.getvalue())

    def test_main_returns_error_when_binary_is_not_configured(self) -> None:
        stdout = io.StringIO()
        stderr = io.StringIO()

        with mock.patch.object(sys, "argv", ["query.py", "--bolt-cli", ""]):
            with mock.patch.object(sys, "stdin", io.StringIO("SELECT 1;")):
                with mock.patch("sys.stdout", stdout), mock.patch("sys.stderr", stderr):
                    exit_code = query.main()

        self.assertEqual(1, exit_code)
        self.assertEqual("", stdout.getvalue())
        self.assertIn("bolt-cli binary not configured", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
