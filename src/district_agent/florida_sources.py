from __future__ import annotations

import json
from pathlib import Path
from typing import Any


DEFAULT_CATALOG = (
    Path(__file__).resolve().parents[2]
    / "data" / "reference" / "florida" / "sources.json"
)


class FloridaSourceCatalog:
    """Curated source guidance for Florida; not a measurement or score dataset."""

    def __init__(self, path: str | Path = DEFAULT_CATALOG):
        self.catalog = json.loads(Path(path).read_text(encoding="utf-8"))
        if self.catalog.get("scope") != "Florida, United States":
            raise ValueError("Florida source catalog has an unexpected scope")
        ids = [item.get("id") for item in self.catalog.get("sources", [])]
        if not ids or len(ids) != len(set(ids)):
            raise ValueError("Florida source catalog is empty or has duplicate IDs")

    def context_for(self, query: str) -> dict[str, Any] | None:
        lowered = query.casefold()
        if "florida" not in lowered and "فلوريدا" not in lowered:
            return None
        return {
            "catalog_version": self.catalog["catalog_version"],
            "scope": self.catalog["scope"],
            "geography_policy": self.catalog["geography_policy"],
            "source_registry": self.catalog["sources"],
            "scoring_readiness": self.catalog["scoring_readiness"],
            "instruction": (
                "This is a source registry only. Do not claim that these datasets were downloaded "
                "or analyzed. The current rubric has no calibrated criteria; do not rank Florida "
                "neighborhoods or invent criterion scores. Report source availability and gaps."
            ),
        }
