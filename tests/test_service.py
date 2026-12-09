import pytest

from bible_mcp.service import MAX_REFS, BibleService, BibleServiceError
from tests.fakes import FakeGateway


@pytest.fixture
def gateway():
    return FakeGateway()


@pytest.fixture
def service(gateway):
    return BibleService(gateway)


def test_list_versions_returns_all_and_passes_index_metadata_through(service):
    rows = service.list_versions()
    assert {(r["language"], r["version"]) for r in rows} == {
        ("en", "KJV"),
        ("en", "NIV"),
        ("hi", "HIOV"),
    }
    kjv = next(r for r in rows if r["version"] == "KJV")
    assert kjv["disclaimer"] == "Public Domain." and kjv["strong"] is True


def test_list_versions_filters_by_language(service):
    assert {r["language"] for r in service.list_versions("hi")} == {"hi"}


def test_list_versions_unknown_language_raises(service):
    with pytest.raises(BibleServiceError, match="unknown language"):
        service.list_versions("xx")


def test_get_verse_returns_resolution_and_disclaimer(service):
    out = service.get_verse("John 3:16", "en", "KJV")
    assert out["cita"] == "John 3:16" and out["texto"].startswith("For God")
    assert out["error"] is None and out["disclaimer"] == "Public Domain."


def test_get_verse_resolver_error_is_returned_not_raised(service):
    out = service.get_verse("John 99:1", "en", "KJV")
    assert out["texto"] is None and "not found" in out["error"]


@pytest.mark.parametrize(
    "lang,version", [("en", "ESV"), ("xx", "KJV"), ("hi", "KJV"), ("tl", "MBB05")]
)
def test_get_verse_unknown_language_or_version_raises(service, lang, version):
    with pytest.raises(BibleServiceError):
        service.get_verse("John 3:16", lang, version)


def test_resolver_is_cached_per_language_version(service, gateway):
    service.get_verse("John 3:16", "en", "KJV")
    service.get_verse("John 3:16", "en", "KJV")
    service.get_verse("John 3:16", "en", "NIV")
    assert gateway.opened == [("en", "KJV"), ("en", "NIV")]


def test_get_verses_batch_keeps_order_and_per_item_errors(service):
    out = service.get_verses(["John 3:16", "John 99:1"], "en", "KJV")
    assert [o["ref"] for o in out] == ["John 3:16", "John 99:1"]
    assert out[0]["error"] is None and out[1]["error"]


def test_get_verses_empty_raises(service):
    with pytest.raises(BibleServiceError, match="at least one"):
        service.get_verses([], "en", "KJV")


def test_get_verses_over_cap_raises(service):
    with pytest.raises(BibleServiceError, match=str(MAX_REFS)):
        service.get_verses(["John 3:16"] * (MAX_REFS + 1), "en", "KJV")


def test_get_verses_exactly_at_cap_is_allowed(service):
    assert len(service.get_verses(["John 3:16"] * MAX_REFS, "en", "KJV")) == MAX_REFS


def test_validate_reference_valid(service):
    assert service.validate_reference("John 3:16") == {
        "valid": True,
        "book": "John",
        "chapter": 3,
        "verse_start": 16,
        "verse_end": 16,
        "error": None,
    }


def test_validate_reference_unparseable(service):
    out = service.validate_reference("nonsense")
    assert out["valid"] is False and "parse" in out["error"]


def test_validate_reference_unknown_book(service):
    out = service.validate_reference("Foo 1:1")
    assert out["valid"] is False and "unknown book" in out["error"]


def test_close_closes_every_cached_resolver_and_is_repeatable(service, gateway):
    service.get_verse("John 3:16", "en", "KJV")
    service.get_verse("John 3:16", "hi", "HIOV")
    service.close()
    service.close()
    assert all(r.closed for r in gateway.resolvers)
