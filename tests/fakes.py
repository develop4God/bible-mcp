"""In-memory ResolverGateway used to test BibleService without databases."""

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

    def resolve(self, ref: str):
        if ref == "John 3:16":
            return ("John 3:16", "For God so loved the world", None)
        return (None, None, f"verse not found: '{ref}'")

    def resolve_many(self, refs):
        return [
            {"ref": r, "cita": c, "texto": t, "error": e}
            for r in refs
            for c, t, e in [self.resolve(r)]
        ]

    def close(self) -> None:
        self.closed = True


class FakeGateway:
    def __init__(self) -> None:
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
        if ref == "Foo 1:1":
            return ParsedRef("Foo", 1, 1, 1)
        return None

    def knows_book(self, name: str) -> bool:
        return name == "John"

    def load_index(self) -> dict:
        return INDEX
