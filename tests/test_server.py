"""The server module must import with the installed mcp SDK and register exactly the v1 tools."""

import asyncio

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from bible_mcp.server import mcp

V1_TOOLS = {"list_versions", "get_verse", "get_verses", "validate_reference"}


def test_server_registers_exactly_the_v1_tools():
    tools = asyncio.run(mcp.list_tools())
    assert {t.name for t in tools} == V1_TOOLS


def test_every_tool_is_marked_read_only():
    tools = asyncio.run(mcp.list_tools())
    assert all(t.annotations and t.annotations.read_only_hint is True for t in tools)


def test_tools_run_on_the_event_loop_thread_so_sqlite_connections_stay_in_one_thread():
    """Sync tools run in worker threads; a SQLite connection must be opened, used and closed in one thread."""
    import inspect

    from bible_mcp import server

    for name in V1_TOOLS:
        assert inspect.iscoroutinefunction(getattr(server, name)), name


def test_an_invalid_request_reports_its_reason_to_the_client():
    with pytest.raises(ToolError, match="unknown version 'NOPE'"):
        asyncio.run(
            mcp.call_tool(
                "get_verse", {"ref": "John 3:16", "language": "en", "version": "NOPE"}
            )
        )
