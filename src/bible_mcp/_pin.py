"""Pin remote data downloads to the bible_versions commit this server was installed with.

Must run BEFORE bible_resolver is imported: it reads BIBLE_VERSIONS_REF at import time. A
resolver older than that feature ignores the variable (see `adapter.DATA_REF`).

The commit has ONE source: the `bible-resolver @ git+...@<sha>` dependency in pyproject.toml.
It is read from the installed resolver (direct_url.json), else from this package's own metadata.
"""

from __future__ import annotations

import json
import os
import re
from importlib.metadata import PackageNotFoundError, distribution

_SHA = re.compile(r"^bible-resolver\s*@\s*git\+\S+@([0-9a-f]{40})\s*(;.*)?$")


def _installed_commit() -> str | None:
    try:
        raw = distribution("bible-resolver").read_text("direct_url.json")
    except PackageNotFoundError:
        return None
    return json.loads(raw).get("vcs_info", {}).get("commit_id") if raw else None


def pinned_commit() -> str | None:
    """The commit this package declares for bible-resolver, from its own metadata."""
    try:
        requires = distribution("bible-mcp").requires or []
    except PackageNotFoundError:
        return None
    return next((m.group(1) for r in requires if (m := _SHA.match(r))), None)


if not os.environ.get("BIBLE_VERSIONS_REF") and (
    _commit := _installed_commit() or pinned_commit()
):
    os.environ["BIBLE_VERSIONS_REF"] = _commit
