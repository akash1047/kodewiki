# Contributing to kodewiki

Thanks for your interest in contributing.

## Development setup

```bash
git clone https://github.com/akash1047/kodewiki
cd kodewiki
uv sync --extra dev
```

## Running tests

```bash
uv run pytest          # all tests
uv run pytest -v       # verbose
uv run pytest tests/test_config.py::TestResolveLlmConfig  # single class
```

CI runs the same command on Python 3.12 and 3.13.

## Project layout

```
src/kodewiki/
  cli.py          # Click commands (chat, mcp, config)
  agent.py        # build_agent + chat_loop + agent tools
  config.py       # LLMConfig, resolution rules (CLI > env > file > defaults)
  mcp_server.py   # create_mcp_server (FastMCP "ask" tool)
tests/            # pytest suite
```

## Style

- Python 3.12+, type-hint every public function.
- Docstrings on public functions and CLI command callbacks.
- Comments only where the *why* is non-obvious — code should read like prose.
- Tests live in `tests/`, mirror the module name (`test_<module>.py`).

## Submitting changes

1. Fork and create a branch off `main`.
2. Make your change with a test.
3. Run `uv run pytest` locally — it must pass.
4. Open a PR. Describe the change, link any issue.

## Reporting bugs

Open an issue with:
- The exact `kodewiki` command run.
- Python version and OS.
- Full traceback or unexpected output.
- Minimal config snippet (with secrets redacted).
