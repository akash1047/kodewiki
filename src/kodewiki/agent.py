import asyncio
import itertools
import pathlib
from dataclasses import dataclass, field

import pathspec
from openai import AsyncOpenAI
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.openai import OpenAIModel
from pydantic_ai.providers.openai import OpenAIProvider
from rich.console import Console
from rich.markdown import Markdown
from rich.live import Live
from rich.spinner import Spinner
from rich.text import Text
from rich.rule import Rule

from kodewiki.config import LLMConfig

_MAX_TREE_CHARS = 40_000     # ~10k tokens — project structure response cap
_MAX_FILE_CHARS = 80_000     # ~20k tokens — single file read cap
_SESSION_CHAR_BUDGET = 200_000  # ~50k tokens — total across all tool calls per session


@dataclass
class Deps:
    project_path: str
    chars_used: int = field(default=0)
    referenced_files: set[str] = field(default_factory=set)


def format_sources(referenced_files: set[str]) -> str:
    """Render a Sources footer for an agent answer, or "" if no files were read."""
    if not referenced_files:
        return ""
    bullets = "\n".join(f"- {p}" for p in sorted(referenced_files))
    return f"\n\n---\n**Sources:**\n{bullets}"


_THINKING_PHRASES = [
    "thinking...",
    "reading context...",
    "processing...",
    "consulting the code...",
    "reasoning...",
    "working on it...",
    "analyzing...",
    "figuring it out...",
]


def _load_gitignore(root: str) -> pathspec.PathSpec:
    gitignore = pathlib.Path(root) / ".gitignore"
    lines = gitignore.read_text().splitlines() if gitignore.exists() else []
    return pathspec.PathSpec.from_lines("gitwildmatch", lines)


def build_agent(config: LLMConfig, console: Console) -> Agent[Deps]:
    """Construct a pydantic-ai Agent wired to an OpenAI-compatible endpoint.

    Registers two project-exploration tools on the agent:
    `get_project_structure` (returns the `.gitignore`-filtered tree) and
    `read_file(relative_path)` (reads a single file beneath the project root,
    rejecting path-traversal attempts). The agent expects `Deps(project_path=...)`
    to be supplied at run-time so the tools know which directory to operate on.

    `console` is used by the tools to emit a one-line activity trace on each
    invocation; pass a quiet `Console` for non-interactive contexts such as the
    MCP server.
    """
    client = AsyncOpenAI(
        base_url=config.base_url,
        api_key=config.api_key or "nokeyneeded",
    )
    model = OpenAIModel(
        config.model,
        provider=OpenAIProvider(openai_client=client),
    )
    agent: Agent[Deps] = Agent(
        model,
        deps_type=Deps,
        system_prompt=(
            "You are a codebase assistant with tools to explore the user's project.\n\n"
            "Workflow:\n"
            "1. Call get_project_structure once to see the file tree.\n"
            "2. Pick only files relevant to the question. Read each file at most once — "
            "you already have its full contents after the first read_file call.\n"
            "3. Skip files unrelated to the question (e.g., don't read test scripts, "
            "__init__.py, or __main__.py unless the question is about them).\n\n"
            "Rules:\n"
            "- Never answer from filenames alone — read contents first.\n"
            "- Never invent commands, functions, flags, or features. Every claim about "
            "the code must be verifiable in a file you have read. If you didn't see it, "
            "don't mention it.\n"
            "- Quote exact identifiers (command names, function names, file paths) as "
            "they appear in the source.\n"
            "- Be specific and concise. No filler."
        ),
    )

    @agent.tool
    def get_project_structure(ctx: RunContext[Deps]) -> str:
        """Return the project directory tree, respecting .gitignore."""
        console.print("[dim]  ⚙ get_project_structure[/dim]")
        if ctx.deps.chars_used >= _SESSION_CHAR_BUDGET:
            return "Error: session token budget exhausted — ask a more targeted question or start a new session."
        root = ctx.deps.project_path
        spec = _load_gitignore(root)
        root_path = pathlib.Path(root)
        lines = []

        for entry in sorted(root_path.rglob("*"), key=lambda p: p.relative_to(root_path).parts):
            rel = entry.relative_to(root_path)
            if ".git" in rel.parts:
                continue
            rel_str = str(rel) + ("/" if entry.is_dir() else "")
            if spec.match_file(rel_str) or spec.match_file(str(rel)):
                continue
            prefix = "  " * (len(rel.parts) - 1)
            label = rel.name + ("/" if entry.is_dir() else "")
            lines.append(f"{prefix}{label}")

        result = "\n".join(lines) if lines else "(empty)"
        if len(result) > _MAX_TREE_CHARS:
            result = result[:_MAX_TREE_CHARS] + f"\n... (truncated — tree exceeded {_MAX_TREE_CHARS // 1000}k chars; consider adding large generated dirs to .gitignore)"
        ctx.deps.chars_used += len(result)
        return result

    @agent.tool
    def read_file(ctx: RunContext[Deps], relative_path: str) -> str:
        """Read and return the contents of a file in the project. Path must be relative to the project root."""
        console.print(f"[dim]  ⚙ read_file({relative_path})[/dim]")
        if ctx.deps.chars_used >= _SESSION_CHAR_BUDGET:
            return "Error: session token budget exhausted — ask a more targeted question or start a new session."
        root = pathlib.Path(ctx.deps.project_path)
        target = (root / relative_path).resolve()

        if not str(target).startswith(str(root.resolve())):
            return "Error: path outside project root"
        if not target.exists():
            return f"Error: {relative_path} not found"
        if not target.is_file():
            return f"Error: {relative_path} is a directory"

        content = target.read_text(errors="replace")
        if not content:
            return f"(file {relative_path} is empty — 0 bytes)"
        if len(content) > _MAX_FILE_CHARS:
            content = content[:_MAX_FILE_CHARS] + f"\n... (truncated — file exceeded {_MAX_FILE_CHARS // 1000}k chars)"
        ctx.deps.chars_used += len(content)
        ctx.deps.referenced_files.add(relative_path)
        return content

    return agent


async def check_connectivity(config: LLMConfig) -> None:
    """Probe the LLM endpoint. Raises RuntimeError with a user-friendly message on failure."""
    import httpx
    url = config.base_url.rstrip("/") + "/models"
    headers = {}
    if config.api_key and config.api_key != "nokeyneeded":
        headers["Authorization"] = f"Bearer {config.api_key}"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url, headers=headers)
        if resp.status_code >= 500:
            raise RuntimeError(
                f"LLM endpoint returned {resp.status_code}.\n"
                f"  URL: {url}\n"
                "  Check that your LLM server is running and healthy."
            )
    except httpx.ConnectError:
        raise RuntimeError(
            f"Cannot reach LLM endpoint: {url}\n"
            "  Make sure the server is running and KODEWIKI_BASE_URL is correct."
        )
    except httpx.TimeoutException:
        raise RuntimeError(
            f"LLM endpoint timed out (5s): {url}\n"
            "  The server may be overloaded or the URL may be wrong."
        )


async def chat_loop(agent: Agent[Deps], project_path: str, console: Console) -> None:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.history import InMemoryHistory

    session: PromptSession = PromptSession(history=InMemoryHistory())
    history = []
    deps = Deps(project_path=project_path)
    phrases = itertools.cycle(_THINKING_PHRASES)

    while True:
        try:
            user_input = await session.prompt_async(">>> ")
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]Bye.[/dim]")
            break

        if user_input.strip().lower() in ("exit", "quit"):
            console.print("[dim]Bye.[/dim]")
            break

        if not user_input.strip():
            continue

        try:
            import time
            full_text = ""
            phrase = next(phrases)
            t_start = time.monotonic()

            with Live(
                Spinner("dots", text=Text(phrase, style="dim")),
                console=console,
                refresh_per_second=12,
                transient=True,
            ) as live:
                async with agent.run_stream(user_input, deps=deps, message_history=history) as result:
                    async for chunk in result.stream_text(delta=True):
                        full_text += chunk
                        if len(full_text) % 80 == 0:
                            live.update(Spinner("dots", text=Text(next(phrases), style="dim")))
                history = result.all_messages()

            elapsed = time.monotonic() - t_start
            console.print(Markdown(full_text + format_sources(deps.referenced_files)))
            console.print(Rule(f"[dim]{elapsed:.2f}s[/dim]", style="dim"))
            deps.referenced_files = set()

        except Exception as e:
            console.print(f"[red bold]Error:[/red bold] {e}")
