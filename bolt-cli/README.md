# Bolt CLI

`bolt-cli` is a native ClickBench engine that runs against a local Bolt binary and
queries a single Parquet file. It is stateless: the benchmark does not rely on a
persistent import step between runs.

## Running

The benchmark resolves the binary in this order:

1. `BOLT_CLI_BINARY`
2. `BOLT_CLI_BIN`
3. `bolt-cli` on `PATH`

For the current local machine, the working binary used in verification was:

`/home/zhangxffff/.config/superpowers/worktrees/bolt-cli/stable-binary/_build/Release/_build/Release/cpp/bolt-cli`

Set `BOLT_CLI_DATASET` to reuse an existing `hits.parquet` path instead of
downloading a local copy into this directory.

## Result Format

Benchmark output follows the standard ClickBench result layout used by the other
engine directories:

- `system`
- `date`
- `machine`
- `load_time`
- `data_size`
- `result`

Queries that Bolt CLI does not currently support are reported as `null` in the
main results file.

## Main Files

- `benchmark.sh`: prepares the benchmark run, then records the ClickBench summary
  fields.
- `run.sh`: executes the benchmark query loop.
- `query.py`: rewrites and runs a single query for smoke testing and benchmark use.
- `test_query.py`: unit tests for the local Python wrapper.
- `template.json`: describes this benchmark configuration for ClickBench.
