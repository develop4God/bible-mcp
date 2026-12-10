"""The server module must import with the installed mcp SDK and register exactly the v1 tools."""

import asyncio
import threading

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from bible_mcp import server
from bible_mcp.server import create_server
from bible_mcp.service import BibleService, BibleServiceError
from tests.fakes import FakeGateway

V1_TOOLS = {"list_versions", "get_verse", "get_verses", "validate_reference"}
DB_TOOLS = {"get_verse", "get_verses"}

mcp = create_server(BibleService(FakeGateway()))


def test_server_registers_exactly_the_v1_tools():
    tools = asyncio.run(mcp.list_tools())
    assert {t.name for t in tools} == V1_TOOLS


def test_every_tool_is_marked_read_only():
    tools = asyncio.run(mcp.list_tools())
    assert all(t.annotations and t.annotations.read_only_hint is True for t in tools)


def verse(ref):
    return {"ref": ref, "cita": ref, "texto": "t", "error": None}


class RecordingService:
    """Stands in for BibleService and records the thread of every call."""

    def __init__(self):
        self.threads = []

    def _record(self):
        self.threads.append(threading.get_ident())

    def list_versions(self, language=None):
        self._record()
        return []

    def get_verse(self, ref, language, version, strong=False):
        self._record()
        self.strong = strong
        return verse(ref)

    def get_verses(self, refs, language, version, strong=False):
        self._record()
        self.strong = strong
        return [verse(ref) for ref in refs]

    def validate_reference(self, ref):
        self._record()
        return {
            "valid": True,
            "book": "A",
            "chapter": 1,
            "verse_start": 1,
            "verse_end": 1,
            "error": None,
        }

    def close(self):
        self._record()


TOOL_CALLS = {
    "list_versions": {"language": "en"},
    "get_verse": {"ref": "A 1:1", "language": "en", "version": "KJV"},
    "get_verses": {"refs": ["A 1:1"], "language": "en", "version": "KJV"},
    "validate_reference": {"ref": "A 1:1"},
}


def test_tool_calls_cover_every_registered_tool():
    assert set(TOOL_CALLS) == V1_TOOLS


def run_with_lifespan(app, calls):
    """Run tool calls inside the server lifespan; exiting it closes the service."""

    async def scenario():
        async with app.settings.lifespan(app):
            for tool, args in calls:
                await app.call_tool(tool, args)
        return threading.get_ident()

    return asyncio.run(scenario())


def test_resolver_calls_and_close_run_on_one_worker_thread_off_the_event_loop():
    """SQLite connections must be opened, used and closed on one thread, not the loop thread."""
    recorder = RecordingService()
    app = create_server(recorder)
    calls = [(t, TOOL_CALLS[t]) for t in sorted(DB_TOOLS)] * 2
    loop_thread = run_with_lifespan(app, calls)
    assert len(recorder.threads) == len(calls) + 1  # + close
    assert len(set(recorder.threads)) == 1
    assert loop_thread not in recorder.threads


@pytest.mark.parametrize("tool", sorted(V1_TOOLS - DB_TOOLS))
def test_index_tools_run_off_the_event_loop_and_off_the_database_thread(tool):
    """list_versions and validate_reference must answer while a database download is queued."""
    recorder = RecordingService()
    app = create_server(recorder)
    loop_thread = run_with_lifespan(
        app, [("get_verse", TOOL_CALLS["get_verse"]), (tool, TOOL_CALLS[tool])]
    )
    db_thread, index_thread, close_thread = recorder.threads
    assert db_thread == close_thread != index_thread
    assert loop_thread not in recorder.threads


def test_index_tools_answer_while_the_database_thread_is_busy():
    release = threading.Event()

    class SlowDb(RecordingService):
        def get_verse(self, *args):
            release.wait(5)
            return verse("x")

    app = create_server(SlowDb())

    async def scenario():
        slow = asyncio.ensure_future(
            app.call_tool("get_verse", TOOL_CALLS["get_verse"])
        )
        await asyncio.wait_for(
            app.call_tool("list_versions", {"language": "en"}), timeout=2
        )
        release.set()
        await slow

    asyncio.run(scenario())


def test_call_turns_a_service_error_into_a_tool_error_with_the_same_message():
    def failing():
        raise BibleServiceError("unknown version 'NOPE'")

    with pytest.raises(ToolError) as info:
        asyncio.run(server._call(None, failing))
    assert str(info.value) == "unknown version 'NOPE'"
    assert isinstance(info.value.__cause__, BibleServiceError)


def test_call_lets_unexpected_errors_propagate_unchanged():
    def broken():
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        asyncio.run(server._call(None, broken))


def test_an_invalid_request_reports_its_reason_to_the_client():
    with pytest.raises(ToolError, match="unknown version 'NOPE'"):
        asyncio.run(
            mcp.call_tool(
                "get_verse", {"ref": "John 3:16", "language": "en", "version": "NOPE"}
            )
        )


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("get_verse", {"ref": "A 1:1", "language": "en", "version": "KJV"}),
        ("get_verses", {"refs": ["A 1:1"], "language": "en", "version": "KJV"}),
    ],
)
def test_strong_is_off_by_default_and_forwarded_when_requested(tool, args):
    recorder = RecordingService()
    app = create_server(recorder)

    asyncio.run(app.call_tool(tool, args))
    assert recorder.strong is False
    asyncio.run(app.call_tool(tool, {**args, "strong": True}))
    assert recorder.strong is True


def test_startup_warns_when_data_is_not_pinned_to_a_checkout(monkeypatch, caplog):
    monkeypatch.delenv("BIBLE_VERSIONS_DIR", raising=False)
    monkeypatch.setattr(server.adapter, "DATA_REF", "main")
    server._warn_if_unpinned_data()
    assert "BIBLE_VERSIONS_DIR is not set" in caplog.text


def test_startup_is_silent_with_a_checkout(monkeypatch, caplog):
    monkeypatch.setenv("BIBLE_VERSIONS_DIR", "/x")
    server._warn_if_unpinned_data()
    assert caplog.text == ""


def test_tools_publish_output_schemas():
    tools = {t.name: t for t in asyncio.run(mcp.list_tools())}
    for name in ("get_verse", "validate_reference"):
        assert "error" in tools[name].output_schema["properties"]
