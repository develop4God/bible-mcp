"""Runs the REAL bible_resolver. Fails on a resolver upgrade that breaks the contract."""

import os
from pathlib import Path

import pytest

from bible_mcp.service import BibleServiceError

CHECKOUT = Path(
    os.environ.get("BIBLE_VERSIONS_DIR", Path(__file__).parents[2] / "bible_versions")
)
pytestmark = [
    pytest.mark.contract,
    pytest.mark.skipif(
        not (CHECKOUT / "index.json").is_file(), reason="no bible_versions checkout"
    ),
]


@pytest.fixture(scope="module")
def service():
    from bible_mcp.adapter import ResolverGateway
    from bible_mcp.service import BibleService

    with pytest.MonkeyPatch.context() as mp:  # restores the environment for later tests
        mp.setenv("BIBLE_VERSIONS_DIR", str(CHECKOUT))
        svc = BibleService(ResolverGateway())
        yield svc
        svc.close()


def test_hindi_john_3_16_uses_native_book_name(service):
    out = service.get_verse("John 3:16", "hi", "HIOV")
    assert out["error"] is None
    assert out["cita"] == "यूहन्ना 3:16" and out["texto"]


def test_range_resolves(service):
    out = service.get_verse("1 Corinthians 13:4-7", "en", "KJV")
    assert out["cita"] == "1 Corinthians 13:4-7" and out["error"] is None


def test_missing_verse_returns_resolver_error(service):
    out = service.get_verse("John 3:99", "en", "KJV")
    assert out["texto"] is None and "verse not found" in out["error"]


def test_german_joel_versification_shift_is_applied(service):
    out = service.get_verse("Joel 2:28", "de", "LU17")
    assert out["error"] is None and out["texto"]
    assert out["cita"].endswith(" 3:1")  # English Joel 2:28 is Joel 3:1 in LU17


def test_list_versions_covers_ten_languages_and_all_versions(service):
    rows = service.list_versions()
    assert len({r["language"] for r in rows}) == 10 and len(rows) == 31


def test_validate_reference_real_books(service):
    assert service.validate_reference("John 3:16")["valid"] is True
    assert service.validate_reference("Hezekiah 1:1")["valid"] is False


def test_strong_returns_numbers_for_a_strong_version_and_plain_text_stays_plain(
    service,
):
    out = service.get_verse("John 3:16", "en", "KJV", strong=True)
    assert "<S>" not in out["texto"] and "loved<S>25</S>" in out["texto_strong"]


def test_strong_numbers_exist_for_an_old_testament_verse(service):
    out = service.get_verse("Genesis 1:1", "es", "RVR1909", strong=True)
    assert out["error"] is None and "<S>" in out["texto_strong"]


def test_strong_on_a_version_without_strong_data_is_rejected(service):
    version = next(r for r in service.list_versions("en") if not r.get("strong"))
    with pytest.raises(BibleServiceError, match="no Strong's"):
        service.get_verse("John 3:16", "en", version["version"], strong=True)


@pytest.mark.parametrize("ref", ["John 3:0", "John 0:1", "John 3:5-0"])
def test_chapter_or_verse_zero_is_invalid_for_both_tools(service, ref):
    out = service.get_verse(ref, "en", "KJV")
    assert out["texto"] is None and "start at 1" in out["error"]
    assert service.validate_reference(ref)["valid"] is False


@pytest.mark.parametrize(
    "ref", ["John 3:20-16", "John 3:16-15"]
)  # 16-15: resolver says "empty"
def test_reversed_range_is_reported_as_invalid_by_both_tools(service, ref):
    out = service.get_verse(ref, "en", "KJV")
    assert out["texto"] is None and "invalid range" in out["error"]
    assert service.validate_reference(ref)["valid"] is False


def test_get_verse_names_an_unknown_book_even_when_the_range_is_reversed(service):
    out = service.get_verse("Hezekiah 1:5-2", "en", "KJV")
    assert "unknown book" in out["error"]
    assert "unknown book" in service.validate_reference("Hezekiah 1:5-2")["error"]


@pytest.mark.parametrize(
    ("ref", "language", "version"),
    [
        ("John 3:16", "en", "KJV"),
        ("Genesis 1:1-5", "en", "KJV"),
        ("Psalms 23:1-6", "es", "RVR1909"),
        ("Romans 8:28-39", "es", "LBLA"),
    ],
)
def test_plain_text_derived_from_strong_text_matches_the_resolvers_plain_text(
    service, ref, language, version
):
    plain = service.get_verse(ref, language, version)
    tagged = service.get_verse(ref, language, version, strong=True)
    assert plain["error"] is None and tagged["texto"] == plain["texto"]
