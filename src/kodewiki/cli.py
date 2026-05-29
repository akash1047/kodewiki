import asyncio
import pathlib
import click
import pathspec
import tomlkit
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box
from kodewiki.config import resolve_llm_config, validate_api_key, CONFIG_PATH, DEFAULT_BASE_URL, DEFAULT_MODEL, PROFILES
from kodewiki.agent import build_agent, chat_loop, check_connectivity
from kodewiki.mcp_server import create_mcp_server

console = Console()

_VALID_KEYS = {"model", "base_url", "api_key"}
_SENSITIVE_KEYS = {"api_key"}


def _normalize_key(key: str) -> str:
    return key.strip().lower().replace("-", "_")


def _split_profile_key(raw: str) -> tuple[str | None, str]:
    """Parse 'chat.model' → ('chat', 'model'). Plain 'model' → (None, 'model')."""
    if "." in raw:
        profile, key = raw.split(".", 1)
        profile = profile.strip().lower()
        if profile not in PROFILES:
            raise click.ClickException(
                f"Unknown profile: {profile}. Valid: {', '.join(PROFILES)}"
            )
        return profile, _normalize_key(key)
    return None, _normalize_key(raw)


def _load_toml() -> tomlkit.TOMLDocument:
    if CONFIG_PATH.exists():
        return tomlkit.parse(CONFIG_PATH.read_text())
    doc = tomlkit.document()
    doc.add("llm", tomlkit.table())
    return doc


def _save_toml(doc: tomlkit.TOMLDocument) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(tomlkit.dumps(doc))


def _censor(key: str, value: str) -> str:
    if key in _SENSITIVE_KEYS and value:
        return value[:4] + "****" + value[-4:] if len(value) > 8 else "****"
    return value


def _load_gitignore(root: str) -> pathspec.PathSpec:
    gitignore = pathlib.Path(root) / ".gitignore"
    lines = gitignore.read_text().splitlines() if gitignore.exists() else []
    return pathspec.PathSpec.from_lines("gitwildmatch", lines)


def _human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def _list_dir(root: str) -> None:
    spec = _load_gitignore(root)
    root_path = pathlib.Path(root)

    table = Table(box=box.SIMPLE, show_header=True, header_style="bold dim")
    table.add_column("", width=2)
    table.add_column("Path", style="cyan")
    table.add_column("Size", justify="right", style="dim")

    shown = 0
    for entry in sorted(root_path.rglob("*"), key=lambda p: p.relative_to(root_path).parts):
        rel = entry.relative_to(root_path)
        if ".git" in rel.parts:
            continue
        rel_str = str(rel) + ("/" if entry.is_dir() else "")
        if spec.match_file(rel_str) or spec.match_file(str(rel)):
            continue
        if entry.is_dir():
            table.add_row("📁", str(rel) + "/", "")
        else:
            table.add_row("📄", str(rel), _human_size(entry.stat().st_size))
        shown += 1

    if shown == 0:
        console.print("[dim]  (no files after gitignore filter)[/dim]")
    else:
        console.print(table)


# ── main ──────────────────────────────────────────────────────────────────────

@click.group()
def main() -> None:
    pass


@main.command()
@click.argument("path", type=click.Path(exists=True, file_okay=False, resolve_path=True))
@click.option("--model", default=None, help="Model name (overrides env/default)")
@click.option("--base-url", default=None, help="Base URL (overrides env/default)")
@click.option("--api-key", default=None, help="API key (overrides env/default)")
def chat(path: str, model: str | None, base_url: str | None, api_key: str | None) -> None:
    """Start interactive chat REPL for a project."""
    llm = resolve_llm_config(
        profile="chat",
        cli_model=model,
        cli_base_url=base_url,
        cli_api_key=api_key,
    )

    try:
        validate_api_key(llm)
    except ValueError as e:
        raise click.ClickException(str(e))

    try:
        asyncio.run(check_connectivity(llm))
    except RuntimeError as e:
        raise click.ClickException(str(e))

    console.print(Panel.fit(
        f"[bold cyan]kodewiki[/bold cyan]\n"
        f"[dim]path:[/dim]  {path}\n"
        f"[dim]model:[/dim] {llm.model}\n"
        f"[dim]url:[/dim]   {llm.base_url}",
        border_style="cyan",
    ))

    agent = build_agent(llm, console)

    tools_table = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
    tools_table.add_column("", style="yellow")
    tools_table.add_column("", style="dim")
    for ts in agent.toolsets:
        for name, tool in ts.tools.items():
            tools_table.add_row(f"⚙ {name}", tool.description)
    console.print(tools_table)

    console.rule("[dim]files[/dim]", style="dim")
    _list_dir(path)

    console.rule("[dim]chat[/dim]", style="dim")
    console.print("[dim]type 'exit' or Ctrl+C to quit[/dim]\n")

    asyncio.run(chat_loop(agent, path, console))


# ── mcp ───────────────────────────────────────────────────────────────────────

@main.command()
@click.argument("path", type=click.Path(exists=True, file_okay=False, resolve_path=True))
@click.option("--transport", type=click.Choice(["stdio", "http"]), default="stdio", show_default=True)
@click.option("--port", default=8765, show_default=True, help="Port for http transport")
@click.option("--token", default=None, envvar="KODEWIKI_MCP_TOKEN", help="Bearer token for HTTP auth (or set KODEWIKI_MCP_TOKEN)")
def mcp(path: str, transport: str, port: int, token: str | None) -> None:
    """Start MCP server for a project."""
    llm = resolve_llm_config(profile="mcp")
    try:
        validate_api_key(llm)
    except ValueError as e:
        raise click.ClickException(str(e))

    server = create_mcp_server(path)
    if transport == "http":
        if not token:
            console.print(
                "[yellow]Warning:[/yellow] HTTP transport running without auth. "
                "Use --token or KODEWIKI_MCP_TOKEN to require a Bearer token."
            )
        console.print(f"[cyan]kodewiki MCP[/cyan] → [bold]http://127.0.0.1:{port}/mcp[/bold]")
        _run_http_server(server, port=port, token=token)
    else:
        server.run(transport="stdio")


def _run_http_server(server, port: int, token: str | None) -> None:
    import uvicorn
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.responses import Response

    middleware = []
    if token:
        expected = f"Bearer {token}"

        class _BearerAuth(BaseHTTPMiddleware):
            async def dispatch(self, request, call_next):
                if request.headers.get("Authorization") != expected:
                    return Response("Unauthorized", status_code=401)
                return await call_next(request)

        middleware.append(_BearerAuth)

    app = server.http_app(middleware=middleware)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


# ── config ────────────────────────────────────────────────────────────────────

@main.group()
def config() -> None:
    """Manage kodewiki configuration."""
    pass


@config.command("init")
def config_init() -> None:
    """Write default config to ~/.config/kodewiki/config.toml."""
    if CONFIG_PATH.exists():
        console.print(f"[yellow]Config already exists:[/yellow] {CONFIG_PATH}")
        console.print("Use [bold]kodewiki config set[/bold] to modify values.")
        return

    doc = tomlkit.document()
    llm = tomlkit.table()
    llm.add("model", DEFAULT_MODEL)
    llm.add("base_url", DEFAULT_BASE_URL)
    llm.add("api_key", "your_api_key_here")
    doc.add("llm", llm)

    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(tomlkit.dumps(doc))
    console.print(f"[green]Config created:[/green] {CONFIG_PATH}")


@config.command("set")
@click.argument("key")
@click.argument("value")
def config_set(key: str, value: str) -> None:
    """Set a config value. Use 'chat.model' or 'mcp.model' for profile overrides."""
    profile, leaf = _split_profile_key(key)
    if leaf not in _VALID_KEYS:
        console.print(f"[red]Unknown key:[/red] {leaf}. Valid keys: {', '.join(sorted(_VALID_KEYS))}")
        raise SystemExit(1)

    doc = _load_toml()
    if "llm" not in doc:
        doc.add("llm", tomlkit.table())

    if profile:
        if profile not in doc["llm"] or not isinstance(doc["llm"][profile], dict):
            doc["llm"][profile] = tomlkit.table()
        doc["llm"][profile][leaf] = value
        label = f"{profile}.{leaf}"
    else:
        doc["llm"][leaf] = value
        label = leaf

    _save_toml(doc)
    display = _censor(leaf, value)
    console.print(f"[green]Set[/green] [cyan]{label}[/cyan] = {display}")


@config.command("show")
@click.argument("key", required=False)
def config_show(key: str | None) -> None:
    """Show config values (api_key is censored). Optionally pass a key (e.g., 'chat.model')."""
    doc = _load_toml()
    llm_cfg = doc.get("llm", {})

    if key:
        profile, leaf = _split_profile_key(key)
        if leaf not in _VALID_KEYS:
            console.print(f"[red]Unknown key:[/red] {leaf}. Valid keys: {', '.join(sorted(_VALID_KEYS))}")
            raise SystemExit(1)
        scope = llm_cfg.get(profile, {}) if profile else llm_cfg
        if not isinstance(scope, dict):
            scope = {}
        value = str(scope.get(leaf, "[dim]not set[/dim]"))
        label = f"{profile}.{leaf}" if profile else leaf
        console.print(f"[cyan]{label}[/cyan] = {_censor(leaf, value)}")
        return

    def _scope_dict(scope_name: str | None) -> dict:
        scope = llm_cfg.get(scope_name, {}) if scope_name else llm_cfg
        if not isinstance(scope, dict):
            return {}
        return {k: str(v) for k, v in scope.items() if not isinstance(v, dict)}

    def _render_scope(title: str, scope_cfg: dict, scope_name: str | None) -> Table:
        table = Table(box=box.SIMPLE, show_header=False, padding=(0, 1), title=f"[bold]{title}[/bold]")
        table.add_column("Key", style="cyan")
        table.add_column("Value")
        table.add_column("Source", style="dim")
        for k in sorted(_VALID_KEYS):
            value = scope_cfg.get(k, "")
            source = "file" if k in scope_cfg else ("inherit" if scope_name else "default")
            display = _censor(k, value) if value else "[dim]not set[/dim]"
            table.add_row(k, display, source)
        return table

    console.print(_render_scope(r"default \[llm]", _scope_dict(None), None))
    for prof in PROFILES:
        console.print(_render_scope(rf"\[llm.{prof}]", _scope_dict(prof), prof))
    console.print(f"[dim]config file: {CONFIG_PATH}[/dim]")
