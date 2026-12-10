"""MCP server entrypoint: thin, read-only tool adapters over BibleService."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncIterator, Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from functools import partial
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import adapter
from .adapter import ResolverGateway
from .service import BibleService, BibleServiceError

READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)

_service = BibleService(ResolverGateway())


# All service work runs on ONE worker thread: SQLite connections must be opened, used and closed
# (see _lifespan) on the same thread, and the blocking work (queries, first-time database download)
# must stay off the event loop so the server keeps answering pings and cancellations.
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bible-mcp")


async def _call[T](func: Callable[..., T], *args: Any) -> T:
    try:
        return await asyncio.get_running_loop().run_in_executor(
            _executor, partial(func, *args)
        )
    except BibleServiceError as exc:
        raise ToolError(str(exc)) from exc


@asynccontextmanager
async def _lifespan(_: MCPServer) -> AsyncIterator[None]:
    """Close every resolver on the worker thread that opened it, while the loop is still alive."""
    try:
        yield
    finally:
        await _call(_service.close)


mcp = MCPServer("bible-mcp", lifespan=_lifespan)


@mcp.tool(annotations=READ_ONLY)
async def list_versions(language: str | None = None) -> list[dict[str, Any]]:
    """List available Bible versions (optionally one language code, e.g. 'hi'), with index metadata."""
    return await _call(_service.list_versions, language)


@mcp.tool(annotations=READ_ONLY)
async def get_verse(
    ref: str, language: str, version: str, strong: bool = False
) -> dict[str, Any]:
    """Resolve an ENGLISH reference (e.g. 'John 3:16', '1 Corinthians 13:4-7') to the native citation and text.

    strong=true also returns texto_strong with Strong's numbers as <S>n</S> after each word
    (only versions with strong=true in list_versions). Tags carry no G/H prefix: the numbers are
    Hebrew for Old Testament books and Greek for New Testament books."""
    return await _call(_service.get_verse, ref, language, version, strong)


@mcp.tool(annotations=READ_ONLY)
async def get_verses(
    refs: list[str], language: str, version: str, strong: bool = False
) -> list[dict[str, Any]]:
    """Batch version of get_verse (max 50 references). Errors are reported per item.

    strong=true adds texto_strong to every item (Strong's numbers as <S>n</S> after each word).
    It is only valid for versions with strong=true in list_versions; any other version fails the
    whole call. Tags carry no G/H prefix: the numbers are Hebrew for Old Testament books and
    Greek for New Testament books."""
    return await _call(_service.get_verses, refs, language, version, strong)


@mcp.tool(annotations=READ_ONLY)
async def validate_reference(ref: str) -> dict[str, Any]:
    """Check that an English reference parses and its book is known.

    Chapter and verse numbers must start at 1 and a verse range must not be reversed.
    No database access."""
    return await _call(_service.validate_reference, ref)


def _warn_if_unpinned_data() -> None:
    """Without a checkout the resolver downloads from `main`, which can outrun the pinned code."""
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
    mcp.run()


if __name__ == "__main__":
    main()
