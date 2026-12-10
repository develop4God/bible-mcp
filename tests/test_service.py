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


def test_get_verse_has_no_strong_field_by_default(service):
    assert "texto_strong" not in service.get_verse("John 3:16", "en", "KJV")


def test_get_verse_strong_adds_tagged_text_and_keeps_plain_text(service):
    out = service.get_verse("John 3:16", "en", "KJV", strong=True)
    assert out["texto"] == "For God so loved the world"
    assert (
        out["texto_strong"]
        == "For<S>1063</S> God<S>2316</S> so loved<S>25</S> the world"
    )


def test_get_verses_strong_keeps_order_and_per_item_errors(service):
    plain_ok, missing = service.get_verses(
        ["John 3:16", "John 9:99"], "en", "KJV", strong=True
    )
    assert "<S>" in plain_ok["texto_strong"] and "<S>" not in plain_ok["texto"]
    assert missing["texto_strong"] is None and "verse not found" in missing["error"]


def test_strong_on_a_version_without_strong_data_raises(service, gateway):
    with pytest.raises(BibleServiceError, match="no Strong's"):
        service.get_verse("John 3:16", "en", "NIV", strong=True)
    assert gateway.opened == []  # rejected before any database is opened


def test_reversed_range_reports_an_invalid_range_not_a_missing_verse(service):
    out = service.get_verse("John 3:20-16", "en", "KJV")
    assert "invalid range" in out["error"] and "verse not found" not in out["error"]
    assert out["texto"] is None


def test_validate_reference_rejects_a_reversed_range_like_get_verse_does(service):
    out = service.validate_reference("John 3:20-16")
    assert out["valid"] is False and "invalid range" in out["error"]


@pytest.mark.parametrize(
    "ref", ["John 3:16", "John 3:16-17"]
)  # single verse and forward range
def test_validate_reference_accepts_single_and_forward_ranges(service, ref):
    assert service.validate_reference(ref)["valid"] is True


ZERO_REFS = ["John 3:0", "John 0:1", "John 3:5-0"]


@pytest.mark.parametrize("ref", ZERO_REFS)
def test_validate_reference_rejects_chapter_or_verse_zero(service, ref):
    out = service.validate_reference(ref)
    assert out["valid"] is False and "start at 1" in out["error"]


@pytest.mark.parametrize("ref", ZERO_REFS)
def test_get_verse_reports_chapter_or_verse_zero_like_validate_reference(service, ref):
    out = service.get_verse(ref, "en", "KJV")
    assert (
        out["texto"] is None
        and out["error"] == service.validate_reference(ref)["error"]
    )


def test_reversed_range_error_is_per_item_in_a_batch(service):
    ok, bad = service.get_verses(["John 3:16", "John 3:20-16"], "en", "KJV")
    assert ok["error"] is None and "invalid range" in bad["error"]


def test_reversed_range_in_an_unknown_book_reports_the_unknown_book(service):
    assert service.get_verse("Foo 1:5-2", "en", "KJV")["error"] == (
        "verse not found: 'Foo 1:5-2'"
    )
    assert "unknown book" in service.validate_reference("Foo 1:5-2")["error"]


def test_missing_verse_keeps_the_resolver_error(service):
    assert "verse not found" in service.get_verse("John 9:99", "en", "KJV")["error"]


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


def test_version_matches_case_insensitively_and_opens_the_canonical_name(
    service, gateway
):
    service.get_verse("John 3:16", "EN", "kjv")
    assert gateway.opened == [("en", "KJV")]


def test_empty_language_is_an_error_not_all_languages(service):
    with pytest.raises(BibleServiceError, match="unknown language"):
        service.list_versions("")


def test_strong_queries_the_database_once_per_batch(service, gateway):
    service.get_verses(["John 3:16", "John 9:99"], "en", "KJV", strong=True)
    assert gateway.resolvers[0].calls == [(["John 3:16", "John 9:99"], True)]


def test_an_unavailable_book_list_keeps_the_resolver_error_instead_of_failing_the_batch(
    service, gateway
):
    gateway.books_error = BibleServiceError("book list unavailable: offline")
    ok, reversed_range = service.get_verses(["John 3:16", "John 3:20-16"], "en", "KJV")
    assert ok["error"] is None
    assert "verse not found" in reversed_range["error"]


def test_validate_reference_still_reports_an_unavailable_book_list(service, gateway):
    gateway.books_error = BibleServiceError("book list unavailable: offline")
    with pytest.raises(BibleServiceError, match="book list unavailable"):
        service.validate_reference("John 3:16")


@pytest.mark.parametrize(
    "index",
    [
        [],
        {},
        {"languages": []},
        {"languages": {"en": {"name": "English"}}},
        {"languages": {"en": {"versions": []}}},
    ],
)
def test_a_malformed_index_is_a_service_error(index):
    with pytest.raises(BibleServiceError, match="malformed"):
        BibleService(FakeGateway(index)).list_versions()


def test_a_malformed_index_is_retried_on_the_next_call():
    gateway = FakeGateway({})
    service = BibleService(gateway)
    with pytest.raises(BibleServiceError):
        service.list_versions()
    gateway.index = FakeGateway().index
    assert service.list_versions("hi")[0]["version"] == "HIOV"
