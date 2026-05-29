# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- LICENSE (MIT), CHANGELOG, CONTRIBUTING guide.
- Pytest suite covering config resolution, CLI commands, agent tool registration, and MCP server factory.
- GitHub Actions CI running pytest on Python 3.12 and 3.13.
- Comprehensive README with installation, commands, configuration, and architecture sections.

## [0.1.0] - 2026-05-29

### Added
- Initial release.
- `kodewiki chat <path>` — interactive REPL with streaming LLM responses, `.gitignore`-aware project tree, and read-once file tool.
- `kodewiki mcp <path>` — FastMCP server exposing a single `ask(question)` tool over stdio or HTTP.
- `kodewiki config` — `init`, `set`, `show` sub-commands for managing `~/.config/kodewiki/config.toml`.
- Profile-scoped configuration (`chat.*`, `mcp.*`) merged from global file, per-project `.kodewiki.toml`, env vars, and CLI flags.
