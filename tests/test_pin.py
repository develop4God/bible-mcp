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


class FakeMcpDist:
    requires = (
        "mcp[cli]>=2.3.0",
        f"bible-resolver @ git+https://github.com/develop4God/bible_versions@{SHA}",
    )


MCP_DIST = FakeMcpDist()


def fake_distributions(resolver_raw, mcp_dist=MCP_DIST):
    def distribution(name):
        if name == "bible-mcp":
            if mcp_dist is None:
                raise PackageNotFoundError(name)
            return mcp_dist
        if resolver_raw is PackageNotFoundError:
            raise PackageNotFoundError(name)
        return FakeDist(resolver_raw)

    return distribution


def test_without_vcs_info_the_commit_comes_from_this_packages_own_pin(monkeypatch):
    for raw in (None, json.dumps({"url": "file:///x"}), PackageNotFoundError):
        monkeypatch.delenv("BIBLE_VERSIONS_REF", raising=False)
        monkeypatch.setattr(importlib.metadata, "distribution", fake_distributions(raw))
        importlib.reload(_pin)
        assert os.environ["BIBLE_VERSIONS_REF"] == SHA
    monkeypatch.delenv("BIBLE_VERSIONS_REF")


def test_nothing_is_set_when_no_commit_is_known(monkeypatch):
    monkeypatch.delenv("BIBLE_VERSIONS_REF", raising=False)
    monkeypatch.setattr(
        importlib.metadata, "distribution", fake_distributions(None, mcp_dist=None)
    )
    importlib.reload(_pin)
    assert "BIBLE_VERSIONS_REF" not in os.environ


def test_the_installed_package_declares_the_pyproject_pin(monkeypatch):
    """The real metadata (not a copy) carries the commit, so there is one place to upgrade."""
    monkeypatch.setenv("BIBLE_VERSIONS_REF", "keep")  # the reload must not change it
    importlib.reload(_pin)  # earlier tests bound a fake `distribution` into _pin
    pyproject = tomllib.loads(
        (Path(__file__).parents[1] / "pyproject.toml").read_text()
    )
    dep = next(
        d
        for d in pyproject["project"]["dependencies"]
        if d.startswith("bible-resolver")
    )
    assert _pin.pinned_commit() == dep.rsplit("@", 1)[1]


def test_no_warning_when_data_is_pinned_to_a_ref(monkeypatch, caplog):
    monkeypatch.delenv("BIBLE_VERSIONS_DIR", raising=False)
    monkeypatch.setattr(adapter, "DATA_REF", SHA)
    server._warn_if_unpinned_data()
    assert caplog.text == ""
