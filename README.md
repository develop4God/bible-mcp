# bible-mcp

Read-only [MCP](https://modelcontextprotocol.io) server over the
[`bible_versions`](https://github.com/develop4God/bible_versions) verse resolver.
It turns an **English** reference (`John 3:16`, `1 Corinthians 13:4-7`) into the native-language
citation and verse text from any shipped Bible database (10 languages, 31 versions), so an agent
quotes verses from the databases instead of from memory.

- Read-only: no tool writes anything. All four tools carry `readOnlyHint`.
- No logic of its own: book names, sanitizing and versification shifts all come from the resolver.
- Local stdio server. A hosted API is a separate, later project.

## Requirements

- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- Either a local checkout of `bible_versions` (recommended, works offline) or network access to
  `raw.githubusercontent.com` (the resolver then downloads and caches databases, hash-checked)

## Install and register with Claude Code

```bash
git clone https://github.com/develop4God/bible-mcp
cd bible-mcp && uv sync

# available in every project (user scope):
claude mcp add --scope user bible \
  -e BIBLE_VERSIONS_DIR=/path/to/bible_versions \
  -- uv run --directory /path/to/bible-mcp bible-mcp

claude mcp get bible        # should say: Connected
```

Tools then appear as `mcp__bible__*`. Remove with `claude mcp remove bible -s user`.

| Variable | Meaning |
|---|---|
| `BIBLE_VERSIONS_DIR` | Path to a `bible_versions` checkout. Databases are read in place. Unset: download from the pinned commit into `~/.cache/bible_resolver/`. |

## Tools

All references are **English** book names, whatever the target language is. Use `list_versions`
to discover valid `language` and `version` values.

| Tool | Arguments | Returns |
|---|---|---|
| `list_versions` | `language?` (e.g. `hi`) | One row per version: `language`, `version`, plus everything `index.json` says (`name`, `strong`, `disclaimer`, ...) |
| `get_verse` | `ref`, `language`, `version`, `strong?` | `{ref, cita, texto, error}` (+ `texto_strong` when `strong` is true, + `disclaimer` when the index has one) |
| `get_verses` | `refs[]` (1 to 50), `language`, `version`, `strong?` | A list of the same objects, in order; errors are per item |
| `validate_reference` | `ref` | `{valid, book, chapter, verse_start, verse_end, error}`; also `valid: false` for chapter or verse 0 and for a reversed range; no database access |

Example, `get_verse("John 3:16", "hi", "HIOV")`:

```json
{ "ref": "John 3:16", "cita": "यूहन्ना 3:16", "texto": "“क्योंकि परमेश्‍वर ने जगत से ...", "error": null }
```

Strong's numbers: with `strong: true` on a version flagged `strong` in `list_versions` (KJV, RVR1909,
LBLA), each item also carries `texto_strong`, e.g. `loved<S>25</S> the world<S>2889</S>`. `texto` stays
plain. Numbers have no `G`/`H` prefix: they are Hebrew for Old Testament books and Greek for New
Testament books.

Errors:

| Situation | Result |
|---|---|
| Verse missing, chapter or verse 0 (`John 3:0` → `invalid reference`), reversed range (`John 3:20-16` → `invalid range`), unparseable reference, unknown book | Returned in the item's `error` field, `texto` is `null` (never blank text) |
| Unknown language or version (both matched case-insensitively), unreachable index or database (reason included), `strong` on a version without Strong's data, empty batch, more than 50 references | Tool error with the reason, e.g. `unknown version 'NOPE' for language 'en'` |

Copyright and attribution: each version's licence text is the `disclaimer` the index carries and
the server passes it through unchanged. Apps that display a version must follow that version's terms
(see the `bible_versions` README, including the BibliaTodo credit requirements).

## License

The code in this repository is [MIT](LICENSE). It does not cover the Bible texts: those belong to
`bible_versions`, and each version keeps its own terms.

## Design

```
MCP client --stdio--> server.py (thin tools) --> service.py (logic) --> ResolverGateway (protocol)
                                                                              |
                                                          adapter.py (only importer of bible_resolver)
                                                                              |
                                                    bible_resolver  -->  bible_versions databases
```

- `service.py` depends only on the `ResolverGateway` protocol, so tests use an in-memory fake.
- `adapter.py` is the only module that imports `bible_resolver`; a resolver upgrade touches one file.
- `server.create_server(service)` is the composition root; `main()` wires the real gateway.
- Threads: everything that touches a resolver (`get_verse`, `get_verses`, close) runs on ONE `db`
  thread (SQLite connections must stay on the thread that opened them); `list_versions` and
  `validate_reference` run on a separate `io` pool, so they still answer while a first-time database
  download is queued. The event loop never blocks. A cancelled call still finishes on its thread.
- Tools return typed results (`VerseResult`, `ValidationResult`), so clients get an output schema.
- With `strong`, each reference is queried once: the plain text is derived from the tagged text
  (a contract test checks it matches the resolver's own plain text).
- A malformed index is a tool error. If the book list is unavailable, `get_verses` keeps the
  resolver's per-item error instead of failing the whole batch.
- One pin: the `bible-resolver @ git+...@<sha>` dependency in `pyproject.toml`. CI checks out
  `bible_versions` at that commit, so code and data always agree. Without `BIBLE_VERSIONS_DIR`, the
  server sets `BIBLE_VERSIONS_REF` to that commit (read from the installed resolver, else from this
  package's own metadata), so downloaded databases and the index match the code too.
  To upgrade: change the sha in `pyproject.toml`, `uv lock`, run the tests.

## Development

```bash
uv run ruff format . && uv run ruff check . && uv run pytest
```

The contract tests (`tests/test_contract.py`) run the real resolver and need a `bible_versions`
checkout: set `BIBLE_VERSIONS_DIR`, or keep it next to this repo as `../bible_versions`. They skip
when none is found. CI runs them on every push and pull request.

## Releasing

Bump `version` in `pyproject.toml` (and `uv lock`) and merge to `main`. The `Release` workflow then
creates the `vX.Y.Z` tag and a GitHub release with generated notes. It skips a version that already
has a release, and can be run by hand from the Actions tab.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `claude mcp get bible` says Failed | Wrong `--directory`, or `uv` not on the PATH of the client; run the registered command by hand |
| `unknown version ... for language ...` | Check `list_versions`; Filipino is `fil`, not `tl` |
| First call is slow or fails offline | No `BIBLE_VERSIONS_DIR`, so the resolver is downloading; set it or warm the cache once online |
| `No module named 'mcp.server.fastmcp'` | An old checkout; this server uses the `mcp` 2.x `MCPServer` API |
