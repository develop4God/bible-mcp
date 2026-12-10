"""Transport-free business logic. Depends only on the ResolverGateway abstraction."""

from __future__ import annotations

import threading
from typing import Any, NamedTuple, NotRequired, Protocol, TypedDict

MAX_REFS = 50


class BibleServiceError(ValueError):
    """The request is invalid (unknown version, bad batch size, ...)."""


class ParsedRef(NamedTuple):
    book: str
    chapter: int
    verse_start: int
    verse_end: int


class VerseResult(TypedDict):
    ref: str
    cita: str | None
    texto: str | None
    error: str | None
    texto_strong: NotRequired[str | None]
    disclaimer: NotRequired[str]


class ValidationResult(TypedDict):
    valid: bool
    book: str | None
    chapter: int | None
    verse_start: int | None
    verse_end: int | None
    error: str | None


class ResolverLike(Protocol):
    def resolve_many(
        self, refs: list[str], keep_strong: bool = False
    ) -> list[dict[str, Any]]: ...
    def close(self) -> None: ...


class ResolverGateway(Protocol):
    """Everything the service needs from the outside world."""

    def open(self, language: str, version: str) -> ResolverLike: ...
    def parse(self, ref: str) -> ParsedRef | None: ...
    def knows_book(self, name: str) -> bool: ...
    def load_index(self) -> dict[str, Any]: ...
    def strip_strong(self, text: str) -> str: ...


class BibleService:
    """Thread-safe for index and book lookups; resolver methods (get_verse(s), close) must all run
    on one thread, because SQLite connections stay on the thread that opened them."""

    def __init__(self, gateway: ResolverGateway) -> None:
        self._gateway = gateway
        self._languages_cache: dict[str, Any] | None = None
        self._index_lock = threading.Lock()
        self._resolvers: dict[tuple[str, str], ResolverLike] = {}

    def _languages(self) -> dict[str, Any]:
        with self._index_lock:
            if self._languages_cache is None:
                self._languages_cache = _checked_languages(self._gateway.load_index())
            return self._languages_cache

    def list_versions(self, language: str | None = None) -> list[dict[str, Any]]:
        languages = self._languages()
        if language is not None and language.lower() not in languages:
            raise BibleServiceError(f"unknown language: {language!r}")
        selected = [language.lower()] if language is not None else list(languages)
        return [
            {"language": lang, "version": version, **meta}
            for lang in selected
            for version, meta in languages[lang]["versions"].items()
        ]

    def _version_meta(self, language: str, version: str) -> tuple[str, dict[str, Any]]:
        """Canonical version name and its metadata; versions match case-insensitively."""
        entry = self._languages().get(language.lower())
        if entry is None:
            raise BibleServiceError(f"unknown language: {language!r}")
        for name, meta in entry["versions"].items():
            if name.lower() == version.lower():
                return name, meta
        raise BibleServiceError(
            f"unknown version {version!r} for language {language!r}"
        )

    def _resolver(self, language: str, version: str) -> ResolverLike:
        key = (language.lower(), version)
        if key not in self._resolvers:
            self._resolvers[key] = self._gateway.open(*key)
        return self._resolvers[key]

    def get_verses(
        self, refs: list[str], language: str, version: str, strong: bool = False
    ) -> list[VerseResult]:
        if not refs:
            raise BibleServiceError("provide at least one reference")
        if len(refs) > MAX_REFS:
            raise BibleServiceError(f"at most {MAX_REFS} references per call")
        version, meta = self._version_meta(language, version)
        if strong and not meta.get("strong"):
            raise BibleServiceError(f"version {version!r} has no Strong's data")
        # One query per reference: with strong, the plain text is derived from the tagged text.
        raw = self._resolver(language, version).resolve_many(refs, keep_strong=strong)
        disclaimer = meta.get("disclaimer")
        results: list[VerseResult] = []
        for item in raw:
            result: VerseResult = self._explain_invalid_reference(
                {
                    "ref": item["ref"],
                    "cita": item["cita"],
                    "texto": item["texto"],
                    "error": item["error"],
                }
            )
            if strong:
                tagged = result["texto"]
                result["texto_strong"] = tagged
                result["texto"] = (
                    self._gateway.strip_strong(tagged) if tagged is not None else None
                )
            if disclaimer:
                result["disclaimer"] = disclaimer
            results.append(result)
        return results

    def get_verse(
        self, ref: str, language: str, version: str, strong: bool = False
    ) -> VerseResult:
        return self.get_verses([ref], language, version, strong)[0]

    def _explain_invalid_reference(self, result: VerseResult) -> VerseResult:
        """Replace the resolver's misleading 'verse not found' for refs like 3:0 or 20-16.

        An unknown book keeps the resolver's own error: that is the first thing to fix. This only
        improves a message, so an unavailable book list keeps the resolver's error too, instead of
        failing the whole batch.
        """
        if not result["error"]:
            return result
        parsed = self._gateway.parse(result["ref"])
        if parsed is None:
            return result
        try:
            known = self._gateway.knows_book(parsed.book)
        except BibleServiceError:
            return result
        if not known:
            return result
        message = _reference_error(parsed, result["ref"])
        return {**result, "error": message} if message else result

    def validate_reference(self, ref: str) -> ValidationResult:
        parsed = self._gateway.parse(ref)
        if parsed is None:
            return _validation(False, None, f"could not parse reference: {ref!r}")
        if not self._gateway.knows_book(parsed.book):
            return _validation(False, parsed, f"unknown book: {parsed.book!r}")
        if message := _reference_error(parsed, ref):
            return _validation(False, parsed, message)
        return _validation(True, parsed, None)

    def close(self) -> None:
        resolvers, self._resolvers = list(self._resolvers.values()), {}
        for resolver in resolvers:
            resolver.close()


def _reference_error(parsed: ParsedRef, ref: str) -> str | None:
    """Why a parsed reference can never resolve, or None. Shared by both tools."""
    if min(parsed.chapter, parsed.verse_start, parsed.verse_end) < 1:
        return f"invalid reference: chapter and verse numbers start at 1: {ref!r}"
    if parsed.verse_end >= parsed.verse_start:
        return None
    return (
        f"invalid range: end verse {parsed.verse_end} is before "
        f"start verse {parsed.verse_start}: {ref!r}"
    )


def _checked_languages(index: Any) -> dict[str, Any]:
    """The index's languages, after checking the shape every method relies on."""
    languages = index.get("languages") if isinstance(index, dict) else None
    if not isinstance(languages, dict) or not all(
        isinstance(entry, dict) and isinstance(entry.get("versions"), dict)
        for entry in languages.values()
    ):
        raise BibleServiceError(
            "version index is malformed: expected languages.<code>.versions"
        )
    return languages


def _validation(
    valid: bool, parsed: ParsedRef | None, error: str | None
) -> ValidationResult:
    return {
        "valid": valid,
        "book": parsed.book if parsed else None,
        "chapter": parsed.chapter if parsed else None,
        "verse_start": parsed.verse_start if parsed else None,
        "verse_end": parsed.verse_end if parsed else None,
        "error": error,
    }
