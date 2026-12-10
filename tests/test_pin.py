"""The data ref is taken from the installed bible-resolver commit, before the resolver imports."""

import importlib
import importlib.metadata
import json
import os
import tomllib
from importlib.metadata import PackageNotFoundError
from pathlib import Path

from bible_mcp import _pin, adapter, server

SHA = "a" * 40


class FakeDist:
    def __init__(self, raw):
        self.raw = raw

    def read_text(self, name):
        return self.raw


def reload_pin(monkeypatch, raw):
    monkeypatch.setattr(importlib.metadata, "distribution", lambda n: FakeDist(raw))
    importlib.reload(_pin)


def test_commit_comes_from_direct_url(monkeypatch):
    monkeypatch.delenv("BIBLE_VERSIONS_REF", raising=False)
    reload_pin(monkeypatch, json.dumps({"vcs_info": {"commit_id": SHA}}))
    assert importlib.import_module("os").environ["BIBLE_VERSIONS_REF"] == SHA
    monkeypatch.delenv("BIBLE_VERSIONS_REF")


def test_explicit_ref_wins(monkeypatch):
    monkeypatch.setenv("BIBLE_VERSIONS_REF", "v1")
    reload_pin(monkeypatch, json.dumps({"vcs_info": {"commit_id": SHA}}))
    assert __import__("os").environ["BIBLE_VERSIONS_REF"] == "v1"


def test_no_vcs_info_or_missing_package_falls_back_to_the_pinned_commit(monkeypatch):
    for raw in (None, json.dumps({"url": "file:///x"})):
        monkeypatch.delenv("BIBLE_VERSIONS_REF", raising=False)
        reload_pin(monkeypatch, raw)
        assert os.environ["BIBLE_VERSIONS_REF"] == _pin.PINNED_COMMIT

    def missing(name):
        raise PackageNotFoundError(name)

    monkeypatch.delenv("BIBLE_VERSIONS_REF", raising=False)
    monkeypatch.setattr(importlib.metadata, "distribution", missing)
    importlib.reload(_pin)
    assert os.environ["BIBLE_VERSIONS_REF"] == _pin.PINNED_COMMIT
    monkeypatch.delenv("BIBLE_VERSIONS_REF")


def test_pinned_commit_matches_pyproject():
    pyproject = tomllib.loads(
        (Path(__file__).parents[1] / "pyproject.toml").read_text()
    )
    rev = pyproject["tool"]["uv"]["sources"]["bible-resolver"]["rev"]
    assert _pin.PINNED_COMMIT == rev


def test_no_warning_when_data_is_pinned_to_a_ref(monkeypatch, caplog):
    monkeypatch.delenv("BIBLE_VERSIONS_DIR", raising=False)
    monkeypatch.setattr(adapter, "DATA_REF", SHA)
    server._warn_if_unpinned_data()
    assert caplog.text == ""
