# bible-mcp

Read-only [MCP](https://modelcontextprotocol.io) server over the
[`bible_versions`](https://github.com/develop4God/bible_versions) verse resolver.
Resolves English references (`John 3:16`, `1 Corinthians 13:4-7`) to the native-language
citation and verse text in any shipped Bible database.

## Tools

| Tool | Purpose |
|---|---|
| `list_versions(language?)` | Languages and versions from `index.json`, with its metadata (disclaimer, Strong's). |
| `get_verse(ref, language, version)` | One reference: native citation and text, or an `error`. |
| `get_verses(refs, language, version)` | Batch (max 50); errors are reported per item. |
| `validate_reference(ref)` | Does the reference parse and is the book known? No database access. |

## Run

```bash
uv sync
BIBLE_VERSIONS_DIR=/path/to/bible_versions uv run bible-mcp   # stdio
claude mcp add bible -e BIBLE_VERSIONS_DIR=/path/to/bible_versions -- uv run --directory /path/to/bible-mcp bible-mcp
```

Without `BIBLE_VERSIONS_DIR` the resolver downloads and caches databases from `main`.

## Design

`service.py` holds the logic and depends only on the `ResolverGateway` protocol.
`adapter.py` is the only module that imports `bible_resolver`. `server.py` is a thin MCPServer layer.
`bible-resolver` is pinned to a commit in `pyproject.toml`; bump it on purpose and run `uv run pytest`
(the contract tests use the real resolver).

## Test

```bash
uv run pytest && uv run ruff check . && uv run ruff format --check .
```
