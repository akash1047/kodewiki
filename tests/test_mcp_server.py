import pathlib

import pytest
from fastmcp import FastMCP

from kodewiki.mcp_server import create_mcp_server


class TestCreateMcpServer:
    def test_returns_fastmcp_instance(self, tmp_path: pathlib.Path):
        server = create_mcp_server(str(tmp_path))
        assert isinstance(server, FastMCP)

    def test_server_named_kodewiki(self, tmp_path: pathlib.Path):
        server = create_mcp_server(str(tmp_path))
        assert server.name == "kodewiki"

    def test_instructions_reference_project_path(self, tmp_path: pathlib.Path):
        server = create_mcp_server(str(tmp_path))
        assert str(tmp_path.resolve()) in server.instructions

    async def test_registers_ask_tool(self, tmp_path: pathlib.Path):
        server = create_mcp_server(str(tmp_path))
        tools = await server.list_tools()
        names = {t.name for t in tools}
        assert "ask" in names
