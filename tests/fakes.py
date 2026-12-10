"""In-memory ResolverGateway used to test BibleService without databases."""

import re

from bible_mcp.service import ParsedRef

INDEX = {
    "languages": {
        "en": {
            "name": "English",
            "primary_version": "KJV",
            "versions": {
                "KJV": {
                    "name": "King James Version",
                    "strong": True,
                    "disclaimer": "Public Domain.",
                },
                "NIV": {"name": "New International Version", "strong": False},
            },
        },
        "hi": {
            "name": "Hindi",
            "primary_version": "HIOV",
            "versions": {"HIOV": {"name": "Hindi OV", "strong": False}},
        },
    }
}


class FakeResolver:
    def __init__(self) -> None:
        self.closed = False
        self.calls: list[tuple[list[str], bool]] = []

    def resolve(self, ref: str, keep_strong: bool = False):
        if ref == "John 3:16":
            text = (
                "For<S>1063</S> God<S>2316</S> so loved<S>25</S> the world"
                if keep_strong
                else "For God so loved the world"
            )
            return ("John 3:16", text, None)
        return (None, None, f"verse not found: '{ref}'")

    def resolve_many(self, refs, keep_strong: bool = False):
        self.calls.append((list(refs), keep_strong))
        return [
            {"ref": r, "cita": c, "texto": t, "error": e}
            for r in refs
            for c, t, e in [self.resolve(r, keep_strong)]
        ]

    def close(self) -> None:
        self.closed = True


class FakeGateway:
    def __init__(self, index: object = INDEX) -> None:
        self.index = index
        self.books_error: Exception | None = None
        self.opened: list[tuple[str, str]] = []
        self.resolvers: list[FakeResolver] = []

    def open(self, language: str, version: str) -> FakeResolver:
        self.opened.append((language, version))
        resolver = FakeResolver()
        self.resolvers.append(resolver)
        return resolver

    def parse(self, ref: str) -> ParsedRef | None:
        if ref == "John 3:16":
            return ParsedRef("John", 3, 16, 16)
        zeros = {
            "John 3:0": ("John", 3, 0, 0),
            "John 0:1": ("John", 0, 1, 1),
            "John 3:5-0": ("John", 3, 5, 0),
        }
        if ref in zeros:
            return ParsedRef(*zeros[ref])
        if ref == "John 3:16-17":
            return ParsedRef("John", 3, 16, 17)
        if ref == "John 3:20-16":
            return ParsedRef("John", 3, 20, 16)
        if ref == "Foo 1:5-2":
            return ParsedRef("Foo", 1, 5, 2)
        if ref == "Foo 1:1":
            return ParsedRef("Foo", 1, 1, 1)
        return None

    def knows_book(self, name: str) -> bool:
        if self.books_error:
            raise self.books_error
        return name == "John"

    def load_index(self):
        return self.index

    def strip_strong(self, text: str) -> str:
        return re.sub(r"<S>\d+</S>", "", text)
