"""MCP server entrypoint: thin, read-only tool adapters over BibleService."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncIterator, Callable
from concurrent.futures import Executor, ThreadPoolExecutor
from contextlib import asynccontextmanager
from functools import partial
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import adapter
from .service import BibleService, BibleServiceError, ValidationResult, VerseResult

READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)


async def _call[T](executor: Executor, func: Callable[..., T], *args: Any) -> T:
    """Run blocking service work off the event loop, so the server keeps answering pings.

    A cancelled call still finishes on its worker thread: Python threads cannot be interrupted.
    """
    try:
        return await asyncio.get_running_loop().run_in_executor(
            executor, partial(func, *args)
        )
    except BibleServiceError as exc:
        raise ToolError(str(exc)) from exc


def create_server(service: BibleService) -> MCPServer:
    """Composition root for the tools. Each server owns its executors.

    Two executors:
    - `db`: ONE thread for everything that touches a resolver (SQLite connections must be opened,
      used and closed on the same thread). A first-time database download queues here.
    - `io`: index and book-list lookups only (list_versions, validate_reference), so they still
      answer while a database is downloading.
    """
    db = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bible-mcp-db")
    io = ThreadPoolExecutor(max_workers=2, thread_name_prefix="bible-mcp-io")

    @asynccontextmanager
    async def lifespan(_: MCPServer) -> AsyncIterator[None]:
        """Close every resolver on the worker thread that opened it, while the loop is alive."""
        try:
            yield
        finally:
            await _call(db, service.close)
            db.shutdown(wait=False)
            io.shutdown(wait=False)

    mcp = MCPServer("bible-mcp", lifespan=lifespan)

    @mcp.tool(annotations=READ_ONLY)
    async def list_versions(language: str | None = None) -> list[dict[str, Any]]:
        """List available Bible versions (optionally one language code, e.g. 'hi'), with index metadata."""
        return await _call(io, service.list_versions, language)

    @mcp.tool(annotations=READ_ONLY)
    async def get_verse(
        ref: str, language: str, version: str, strong: bool = False
    ) -> VerseResult:
        """Resolve an ENGLISH reference (e.g. 'John 3:16', '1 Corinthians 13:4-7') to the native citation and text.

        strong=true also returns texto_strong with Strong's numbers as <S>n</S> after each word
        (only versions with strong=true in list_versions). Tags carry no G/H prefix: the numbers are
        Hebrew for Old Testament books and Greek for New Testament books."""
        return await _call(db, service.get_verse, ref, language, version, strong)

    @mcp.tool(annotations=READ_ONLY)
    async def get_verses(
        refs: list[str], language: str, version: str, strong: bool = False
    ) -> list[VerseResult]:
        """Batch version of get_verse (max 50 references). Errors are reported per item.

        strong=true adds texto_strong to every item (Strong's numbers as <S>n</S> after each word).
        It is only valid for versions with strong=true in list_versions; any other version fails the
        whole call. Tags carry no G/H prefix: the numbers are Hebrew for Old Testament books and
        Greek for New Testament books."""
        return await _call(db, service.get_verses, refs, language, version, strong)

    @mcp.tool(annotations=READ_ONLY)
    async def validate_reference(ref: str) -> ValidationResult:
        """Check that an English reference parses and its book is known.

        Chapter and verse numbers must start at 1 and a verse range must not be reversed.
        No database access."""
        return await _call(io, service.validate_reference, ref)

    return mcp


def _warn_if_unpinned_data() -> None:
    """Without a checkout or a pinned ref the resolver downloads from `main`."""
    if not os.environ.get("BIBLE_VERSIONS_DIR") and adapter.DATA_REF == "main":
        logging.getLogger("bible_mcp").warning(
            "BIBLE_VERSIONS_DIR is not set: Bible data is downloaded from bible_versions `main`, "
            "not the commit this server is pinned to. Set it to a checkout for matching data."
        )


def main() -> None:
    logging.basicConfig(
        level=logging.WARNING
    )  # stderr; stdout is the MCP stdio channel
    _warn_if_unpinned_data()
    create_server(BibleService(adapter.ResolverGateway())).run()


if __name__ == "__main__":
    main()
