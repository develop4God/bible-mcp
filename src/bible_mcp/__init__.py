"""Read-only MCP server over the bible_versions verse resolver."""

# Must run before any module imports bible_resolver (it reads BIBLE_VERSIONS_REF at import time).
from . import _pin  # noqa: F401
