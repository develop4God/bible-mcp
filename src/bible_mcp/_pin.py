"""Pin remote data downloads to the bible_versions commit this server was installed with.

Must run BEFORE bible_resolver is imported: it reads BIBLE_VERSIONS_REF at import time. A
resolver older than that feature ignores the variable (see `data_ref`).
"""

from __future__ import annotations

import json
import os
from importlib.metadata import PackageNotFoundError, distribution


def _installed_commit() -> str | None:
    try:
        raw = distribution("bible-resolver").read_text("direct_url.json")
    except PackageNotFoundError:
        return None
    return json.loads(raw).get("vcs_info", {}).get("commit_id") if raw else None


if not os.environ.get("BIBLE_VERSIONS_REF") and (_commit := _installed_commit()):
    os.environ["BIBLE_VERSIONS_REF"] = _commit
