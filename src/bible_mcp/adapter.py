"""The only module that imports bible_resolver (and the network). Keeps upgrades local."""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import Any

from bible_resolver import VerseResolver, database_path, load_books_sot, parse_en_ref
from bible_resolver.books_sot import FETCH_TIMEOUT, RAW_BASE

from .service import ParsedRef


class ResolverGateway:
    """ResolverGateway backed by bible_resolver. Set BIBLE_VERSIONS_DIR to use a local checkout."""

    def __init__(self) -> None:
        self._books: dict[str, int] | None = None

    def open(self, language: str, version: str) -> VerseResolver:
        return VerseResolver(str(database_path(language, version)), language=language)

    def parse(self, ref: str) -> ParsedRef | None:
        parsed = parse_en_ref(ref)
        return ParsedRef(*parsed) if parsed else None

    def knows_book(self, name: str) -> bool:
        if self._books is None:
            self._books = load_books_sot()
        return name in self._books

    def load_index(self) -> dict[str, Any]:
        checkout = os.environ.get("BIBLE_VERSIONS_DIR")
        if checkout:
            return json.loads((Path(checkout).expanduser() / "index.json").read_bytes())
        with urllib.request.urlopen(
            f"{RAW_BASE}/index.json", timeout=FETCH_TIMEOUT
        ) as resp:
            return json.loads(resp.read())
