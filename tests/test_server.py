"""The server module must import with the installed mcp SDK and register exactly the v1 tools."""

import asyncio
import threading

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from bible_mcp import server
from bible_mcp.server import mcp
from bible_mcp.service import BibleServiceError

V1_TOOLS = {"list_versions", "get_verse", "get_verses", "validate_reference"}


def test_server_registers_exactly_the_v1_tools():
    tools = asyncio.run(mcp.list_tools())
    assert {t.name for t in tools} == V1_TOOLS


def test_every_tool_is_marked_read_only():
    tools = asyncio.run(mcp.list_tools())
    assert all(t.annotations and t.annotations.read_only_hint is True for t in tools)


class RecordingService:
    """Stands in for BibleService and records the thread of every call."""

    def __init__(self):
        self.threads = []

    def _record(self):
        self.threads.append(threading.get_ident())

    def get_verse(self, ref, language, version):
        self._record()
        return {"ref": ref}

    def close(self):
        self._record()


def test_all_service_calls_and_lifespan_close_run_on_one_worker_thread_off_the_event_loop(
    monkeypatch,
):
    """SQLite connections must be opened, used and closed on one thread, and not on the loop thread."""
    recorder = RecordingService()
    monkeypatch.setattr(server, "_service", recorder)

    async def scenario():
        loop_thread = threading.get_ident()
        async with server._lifespan(mcp):  # exiting the lifespan closes the service
            for ref in ("A 1:1", "B 2:2"):
                await mcp.call_tool(
                    "get_verse", {"ref": ref, "language": "en", "version": "KJV"}
                )
        return loop_thread

    loop_thread = asyncio.run(scenario())
    assert len(recorder.threads) == 3
    assert len(set(recorder.threads)) == 1
    assert loop_thread not in recorder.threads


def test_call_turns_a_service_error_into_a_tool_error_with_the_same_message():
    def failing():
        raise BibleServiceError("unknown version 'NOPE'")

    with pytest.raises(ToolError) as info:
        asyncio.run(server._call(failing))
    assert str(info.value) == "unknown version 'NOPE'"
    assert isinstance(info.value.__cause__, BibleServiceError)


def test_call_lets_unexpected_errors_propagate_unchanged():
    def broken():
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        asyncio.run(server._call(broken))


def test_an_invalid_request_reports_its_reason_to_the_client():
    with pytest.raises(ToolError, match="unknown version 'NOPE'"):
        asyncio.run(
            mcp.call_tool(
                "get_verse", {"ref": "John 3:16", "language": "en", "version": "NOPE"}
            )
        )
