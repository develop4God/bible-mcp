"""The only module that imports bible_resolver (and the network). Keeps upgrades local."""

from __future__ import annotations

import json
import os
import threading
import urllib.request
from pathlib import Path
from typing import Any

from bible_resolver import (
    BooksSotError,
    DatabaseIntegrityError,
    DatabaseNotFoundError,
    VerseResolver,
    books_sot,
    clean_verse_text,
    database_path,
    load_books_sot,
    parse_en_ref,
)

from .service import BibleServiceError, ParsedRef

# The resolver downloads databases from DATA_REF (BIBLE_VERSIONS_REF, set by _pin); the index must
# come from the same ref so its hashes match. Older resolvers always used `main`.
DATA_REF = getattr(books_sot, "DATA_REF", "main")
INDEX_URL = f"https://raw.githubusercontent.com/develop4God/bible_versions/{DATA_REF}/index.json"
FETCH_TIMEOUT = 10


class ResolverGateway:
    """ResolverGateway backed by bible_resolver. Set BIBLE_VERSIONS_DIR to use a local checkout."""

    def __init__(self) -> None:
        self._books: dict[str, int] | None = None
        self._books_lock = threading.Lock()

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
        with self._books_lock:
            if self._books is None:
                try:
                    self._books = load_books_sot()
                except (BooksSotError, OSError) as exc:
                    raise BibleServiceError(f"book list unavailable: {exc}") from exc
            return name in self._books

    def strip_strong(self, text: str) -> str:
        # Same cleaning the resolver applies without keep_strong; the contract tests check it.
        return clean_verse_text(text)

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
