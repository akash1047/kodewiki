import asyncio
import pathlib
from fastmcp import FastMCP
from rich.console import Console
from kodewiki.config import resolve_llm_config, validate_api_key
from kodewiki.agent import build_agent, Deps, format_sources

_null_console = Console(stderr=True, quiet=True)


def create_mcp_server(project_path: str) -> FastMCP:
    """Build a FastMCP server that exposes a single `ask(question)` tool.

    The tool resolves the LLM config under the `mcp` profile each call, builds
    a fresh agent, and runs it synchronously against `project_path`. Returns
    the assembled `FastMCP` instance; the caller is responsible for invoking
    `.run(transport=...)` to start serving.
    """
    root = pathlib.Path(project_path).resolve()
    mcp = FastMCP(
        name="kodewiki",
        instructions=f"Codebase assistant for project at {root}. Use tools to explore and query the project.",
    )

    @mcp.tool
    def ask(question: str) -> str:
        """Ask a question about the project codebase. The agent will explore files as needed and return a full answer."""
        import sys
        print(f"[kodewiki] ask: {question}", file=sys.stderr, flush=True)
        config = resolve_llm_config(profile="mcp")
        try:
            validate_api_key(config)
        except ValueError as e:
            return f"Configuration error: {e}"
        agent = build_agent(config, _null_console)
        deps = Deps(project_path=str(root))

        async def _run() -> str:
            result = await agent.run(question, deps=deps)
            return result.output + format_sources(deps.referenced_files)

        return asyncio.run(_run())

    return mcp
