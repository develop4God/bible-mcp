"""Transport-free business logic. Depends only on the ResolverGateway abstraction."""

from __future__ import annotations

from typing import Any, NamedTuple, Protocol

MAX_REFS = 50


class BibleServiceError(ValueError):
    """The request is invalid (unknown version, bad batch size, ...)."""


class ParsedRef(NamedTuple):
    book: str
    chapter: int
    verse_start: int
    verse_end: int


class ResolverLike(Protocol):
    def resolve_many(self, refs: list[str]) -> list[dict[str, Any]]: ...
    def close(self) -> None: ...


class ResolverGateway(Protocol):
    """Everything the service needs from the outside world."""

    def open(self, language: str, version: str) -> ResolverLike: ...
    def parse(self, ref: str) -> ParsedRef | None: ...
    def knows_book(self, name: str) -> bool: ...
    def load_index(self) -> dict[str, Any]: ...


class BibleService:
    def __init__(self, gateway: ResolverGateway) -> None:
        self._gateway = gateway
        self._index: dict[str, Any] | None = None
        self._resolvers: dict[tuple[str, str], ResolverLike] = {}

    def _languages(self) -> dict[str, Any]:
        if self._index is None:
            self._index = self._gateway.load_index()
        return self._index["languages"]

    def list_versions(self, language: str | None = None) -> list[dict[str, Any]]:
        languages = self._languages()
        if language is not None and language.lower() not in languages:
            raise BibleServiceError(f"unknown language: {language!r}")
        selected = [language.lower()] if language else list(languages)
        return [
            {"language": lang, "version": version, **meta}
            for lang in selected
            for version, meta in languages[lang]["versions"].items()
        ]

    def _version_meta(self, language: str, version: str) -> dict[str, Any]:
        entry = self._languages().get(language.lower())
        if entry is None:
            raise BibleServiceError(f"unknown language: {language!r}")
        meta = entry["versions"].get(version)
        if meta is None:
            raise BibleServiceError(
                f"unknown version {version!r} for language {language!r}"
            )
        return meta

    def _resolver(self, language: str, version: str) -> ResolverLike:
        key = (language.lower(), version)
        if key not in self._resolvers:
            self._resolvers[key] = self._gateway.open(*key)
        return self._resolvers[key]

    def get_verses(
        self, refs: list[str], language: str, version: str
    ) -> list[dict[str, Any]]:
        if not refs:
            raise BibleServiceError("provide at least one reference")
        if len(refs) > MAX_REFS:
            raise BibleServiceError(f"at most {MAX_REFS} references per call")
        meta = self._version_meta(language, version)
        results = self._resolver(language, version).resolve_many(refs)
        disclaimer = meta.get("disclaimer")
        if disclaimer:
            results = [{**r, "disclaimer": disclaimer} for r in results]
        return results

    def get_verse(self, ref: str, language: str, version: str) -> dict[str, Any]:
        return self.get_verses([ref], language, version)[0]

    def validate_reference(self, ref: str) -> dict[str, Any]:
        parsed = self._gateway.parse(ref)
        if parsed is None:
            return _validation(False, None, f"could not parse reference: {ref!r}")
        if not self._gateway.knows_book(parsed.book):
            return _validation(False, parsed, f"unknown book: {parsed.book!r}")
        return _validation(True, parsed, None)

    def close(self) -> None:
        resolvers, self._resolvers = list(self._resolvers.values()), {}
        for resolver in resolvers:
            resolver.close()


def _validation(
    valid: bool, parsed: ParsedRef | None, error: str | None
) -> dict[str, Any]:
    return {
        "valid": valid,
        "book": parsed.book if parsed else None,
        "chapter": parsed.chapter if parsed else None,
        "verse_start": parsed.verse_start if parsed else None,
        "verse_end": parsed.verse_end if parsed else None,
        "error": error,
    }
