# kodewiki

Codebase ingestion and query tool. Point it at a project directory; ask questions in plain English.

## Features

- Interactive REPL (`chat`) — streaming LLM-backed answers about any codebase
- MCP server (`mcp`) — expose the same agent as an MCP tool for external clients (Claude Code, etc.)
- `.gitignore`-aware file tree ingestion
- Profile-specific config (`chat.*`, `mcp.*`) with env-var and CLI overrides

## Installation

```bash
pip install kodewiki
# or with uv
uv tool install kodewiki
```

## Quick Start

```bash
# 1. Write a default config file
kodewiki config init

# 2. Set your API key (and optionally model/URL)
kodewiki config set api_key <your-key>
kodewiki config set model gpt-4o

# 3. Chat with a project
kodewiki chat ./my-project

# 4. Or start an MCP server
kodewiki mcp ./my-project --transport http --port 8765
```

## Commands

### `kodewiki chat <path>`

Start an interactive REPL for the project at `<path>`.

```
Options:
  --model TEXT      Override model name
  --base-url TEXT   Override base URL
  --api-key TEXT    Override API key
```

### `kodewiki mcp <path>`

Start an MCP server that exposes a single `ask` tool.

```
Options:
  --transport [stdio|http]   Transport protocol (default: stdio)
  --port INTEGER             Port for HTTP transport (default: 8765)
```

#### MCP tool: `ask(question: str) -> str`

Accepts a natural-language question about the project, returns the agent's answer.

**HTTP transport:** serves the MCP protocol (JSON-RPC) at `http://127.0.0.1:<port>/mcp`. Connect with an MCP client (e.g. `mcp` CLI, Claude Code, FastMCP client), not raw `curl` — the endpoint is not a plain REST API.

### `kodewiki config`

Manage `~/.config/kodewiki/config.toml`.

| Sub-command | Description |
|-------------|-------------|
| `init` | Write default config file |
| `set <key> <value>` | Set a config value |
| `show [key]` | Show config (API keys censored) |

**Key format:** `<key>` or `<profile>.<key>` where profile is `chat` or `mcp`.

```bash
kodewiki config set model qwen3-coder-next
kodewiki config set chat.model gpt-4o          # only for `chat` command
kodewiki config set mcp.base_url http://localhost:11434/v1
kodewiki config show
kodewiki config show chat.model
```

## Configuration

Config file: `~/.config/kodewiki/config.toml`

```toml
[llm]
model    = "qwen3-coder-next"
base_url = "https://ollama.com/v1"
api_key  = "your_api_key_here"

[llm.chat]
model = "gpt-4o"   # overrides [llm] for `chat` command only

[llm.mcp]
api_key = "different-key"
```

Per-project config: `.kodewiki.toml` (same format, merged over global).

### Environment Variables

| Variable | Applies to |
|----------|------------|
| `KODEWIKI_MODEL` | all commands |
| `KODEWIKI_BASE_URL` | all commands |
| `KODEWIKI_API_KEY` | all commands |
| `KODEWIKI_CHAT_MODEL` | `chat` only |
| `KODEWIKI_MCP_API_KEY` | `mcp` only |
| *(etc.)* | profile-scoped variants follow `KODEWIKI_<PROFILE>_<SUFFIX>` |

**Resolution order** (highest wins): CLI flag → profile env var → global env var → profile config → global config → built-in default.

### Defaults

| Setting | Default |
|---------|---------|
| `model` | `qwen3-coder-next` |
| `base_url` | `https://ollama.com/v1` |
| `api_key` | *(none)* |

## Architecture

```
CLI (click)
  ├── chat  →  resolve_llm_config  →  build_agent  →  chat_loop (REPL)
  ├── mcp   →  create_mcp_server   →  FastMCP (ask tool)
  └── config → init / set / show   →  ~/.config/kodewiki/config.toml
```

The agent gets two tools injected automatically:
- `get_project_structure` — returns `.gitignore`-filtered directory tree
- `read_file(relative_path)` — reads a file relative to the project root

## Development

```bash
uv sync --extra dev
uv run pytest
```

## License

MIT
