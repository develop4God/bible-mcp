"""FastMCP entrypoint: thin, read-only tool adapters over BibleService."""

from __future__ import annotations

import atexit
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .adapter import ResolverGateway
from .service import BibleService

READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)

mcp = FastMCP("bible-mcp")
_service = BibleService(ResolverGateway())
atexit.register(_service.close)


@mcp.tool(annotations=READ_ONLY)
def list_versions(language: str | None = None) -> list[dict[str, Any]]:
    """List available Bible versions (optionally one language code, e.g. 'hi'), with index metadata."""
    return _service.list_versions(language)


@mcp.tool(annotations=READ_ONLY)
def get_verse(ref: str, language: str, version: str) -> dict[str, Any]:
    """Resolve an ENGLISH reference (e.g. 'John 3:16', '1 Corinthians 13:4-7') to the native citation and text."""
    return _service.get_verse(ref, language, version)


@mcp.tool(annotations=READ_ONLY)
def get_verses(refs: list[str], language: str, version: str) -> list[dict[str, Any]]:
    """Batch version of get_verse (max 50 references). Errors are reported per item."""
    return _service.get_verses(refs, language, version)


@mcp.tool(annotations=READ_ONLY)
def validate_reference(ref: str) -> dict[str, Any]:
    """Check that an English reference parses and its book is known. No database access."""
    return _service.validate_reference(ref)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
