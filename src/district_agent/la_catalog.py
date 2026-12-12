from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


DEFAULT_DATASET = (
    Path(__file__).resolve().parents[2]
    / "data" / "reference" / "los_angeles" / "neighborhood_councils.geojson"
)


def _normalize(value: str) -> str:
    value = value.upper().replace("LOS ANGELES", " LA ")
    value = re.sub(r"\bN(?:EIGHBORHOOD)?\s+COUNCIL\b|\bNC\b|[^A-Z0-9]+", " ", value)
    return " ".join(value.split())


class LosAngelesNeighborhoodCatalog:
    """Official LA certified Neighborhood Council boundary index (not a score source)."""

    def __init__(self, path: str | Path = DEFAULT_DATASET):
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        features = payload.get("features", [])
        records = []
        for feature in features:
            properties = feature.get("properties") or {}
            name = str(properties.get("NAME") or "").strip()
            nc_id = properties.get("NC_ID")
            geometry = feature.get("geometry")
            if not name or nc_id is None or not geometry:
                continue
            records.append({
                "name": name,
                "normalized_name": _normalize(name),
                "nc_id": int(nc_id),
                "geometry_type": geometry.get("type", "unknown"),
            })
        ids = [record["nc_id"] for record in records]
        if not records or len(ids) != len(set(ids)):
            raise ValueError("Los Angeles neighborhood catalog is empty or has duplicate IDs")
        self.records = sorted(records, key=lambda record: record["name"])

    def names(self) -> list[str]:
        return [record["name"] for record in self.records]

    def matches(self, query: str) -> list[dict[str, Any]]:
        normalized = _normalize(query)
        if not normalized:
            return []
        exact = [record for record in self.records if record["normalized_name"] == normalized]
        if exact:
            return exact
        return [record for record in self.records if (
            record["normalized_name"] in normalized
            or normalized in record["normalized_name"]
        )]

    def context_for(self, query: str) -> dict[str, Any] | None:
        matched = self.matches(query)
        is_la_query = bool(re.search(r"\bLOS\s+ANGELES\b", query, flags=re.IGNORECASE)) or bool(matched)
        if not is_la_query:
            return None
        return {
            "area_system": "City of Los Angeles certified Neighborhood Councils",
            "boundary_count": len(self.records),
            "matched_official_areas": [record["name"] for record in matched],
            "official_area_names": self.names(),
            "limitation": (
                "These are governance-area boundaries, not a complete canonical list of every "+
                "vernacular neighborhood; this catalog supplies names/boundary context only, " +
                "not measured services or livability scores."
            ),
        }
