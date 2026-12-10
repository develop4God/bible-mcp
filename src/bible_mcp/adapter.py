"""The only module that imports bible_resolver (and the network). Keeps upgrades local."""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import Any

from bible_resolver import (
    BooksSotError,
    DatabaseIntegrityError,
    DatabaseNotFoundError,
    VerseResolver,
    books_sot,
    database_path,
    load_books_sot,
    parse_en_ref,
)

from .service import BibleServiceError, ParsedRef

# Own constants: the resolver's equivalents are not public API. The resolver downloads databases
# from `main` too, so without BIBLE_VERSIONS_DIR index and data track `main`, not the pinned rev.
DATA_REF = getattr(books_sot, "DATA_REF", "main")  # older resolvers always use main
INDEX_URL = f"https://raw.githubusercontent.com/develop4God/bible_versions/{DATA_REF}/index.json"
FETCH_TIMEOUT = 10


class ResolverGateway:
    """ResolverGateway backed by bible_resolver. Set BIBLE_VERSIONS_DIR to use a local checkout."""

    def __init__(self) -> None:
        self._books: dict[str, int] | None = None

    def open(self, language: str, version: str) -> VerseResolver:
        try:
            return VerseResolver(
                str(database_path(language, version)), language=language
            )
        except (DatabaseNotFoundError, DatabaseIntegrityError) as exc:
            raise BibleServiceError(f"database unavailable: {exc}") from exc

    def parse(self, ref: str) -> ParsedRef | None:
        parsed = parse_en_ref(ref)
        return ParsedRef(*parsed) if parsed else None

    def knows_book(self, name: str) -> bool:
        if self._books is None:
            try:
                self._books = load_books_sot()
            except (BooksSotError, OSError) as exc:
                raise BibleServiceError(f"book list unavailable: {exc}") from exc
        return name in self._books

    def load_index(self) -> dict[str, Any]:
        checkout = os.environ.get("BIBLE_VERSIONS_DIR")
        try:
            if checkout:
                data = (Path(checkout).expanduser() / "index.json").read_bytes()
            else:
                with urllib.request.urlopen(INDEX_URL, timeout=FETCH_TIMEOUT) as resp:
                    data = resp.read()
            return json.loads(data)
        except (OSError, ValueError) as exc:
            raise BibleServiceError(f"version index unavailable: {exc}") from exc
