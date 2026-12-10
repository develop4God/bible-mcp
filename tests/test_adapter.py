"""Adapter failures must reach the agent as BibleServiceError with a reason."""

import urllib.error

import pytest

from bible_mcp import adapter
from bible_mcp.service import BibleServiceError


def test_missing_local_index_is_a_service_error(monkeypatch, tmp_path):
    monkeypatch.setenv("BIBLE_VERSIONS_DIR", str(tmp_path))
    with pytest.raises(BibleServiceError, match="version index unavailable"):
        adapter.ResolverGateway().load_index()


def test_corrupt_index_is_a_service_error(monkeypatch, tmp_path):
    (tmp_path / "index.json").write_text("{nope")
    monkeypatch.setenv("BIBLE_VERSIONS_DIR", str(tmp_path))
    with pytest.raises(BibleServiceError, match="version index unavailable"):
        adapter.ResolverGateway().load_index()


def test_network_failure_is_a_service_error(monkeypatch):
    monkeypatch.delenv("BIBLE_VERSIONS_DIR", raising=False)

    def boom(*a, **k):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(adapter.urllib.request, "urlopen", boom)
    with pytest.raises(BibleServiceError, match="offline"):
        adapter.ResolverGateway().load_index()
