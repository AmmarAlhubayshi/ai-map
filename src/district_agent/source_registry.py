"""Unified source registry and per-criterion source status.

Merges the global catalog with regional catalogs (United States, Florida) into
one normalized view. For a place it reports, per rubric criterion, which
sources are connected, which are only cataloged, and which criteria have no
source at all. Missing sources are reported as unavailable, never as zero.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


REFERENCE_DIR = Path(__file__).resolve().parents[2] / "data" / "reference"
RUBRIC_PATH = Path(__file__).with_name("rubric_v2.json")

# The US catalog describes what each source supports in free terms; this is the
# reviewed mapping from those sources to rubric criteria.
US_CRITERIA = {
    "census_acs_5y": ["housing_cost"],
    "census_tiger_line": [],
    "usgs_naip": ["environment_green", "urban_planning"],
    "usgs_naip_dictionary": [],
    "sentinel_2": ["environment_green"],
    "fbi_nibrs_ucr": ["safety"],
    "epa_aqs": ["environment_green", "daily_comfort"],
    "usgs_padus": ["environment_green"],
    "fta_ntd": ["mobility"],
    "openstreetmap": ["basic_services", "mobility", "urban_planning"],
}
US_MARKERS = ("usa", "united states", "u.s.", "الولايات المتحدة", "أمريكا", "estados unidos", "états-unis")
FLORIDA_MARKERS = ("florida", "فلوريدا")


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


class SourceRegistry:
    def __init__(self, reference_dir: Path = REFERENCE_DIR, rubric_path: Path = RUBRIC_PATH):
        self.global_catalog = _load(reference_dir / "global" / "sources.json")
        self.us_catalog = _load(reference_dir / "us" / "sources.json")
        self.florida_catalog = _load(reference_dir / "florida" / "sources.json")
        self.criteria = [item["id"] for item in _load(rubric_path)["criteria"]]
        self.sources = self._normalize()
        self._validate()

    def _normalize(self) -> list[dict[str, Any]]:
        rows = []
        for item in self.global_catalog["sources"]:
            rows.append({
                "id": item["id"], "name": item["name"], "publisher": item["publisher"], "url": item["url"],
                "region": "global", "criteria": list(item["criteria"]), "integration": item["integration"],
                "license": item["license"], "limits": list(item["limits"]),
            })
        for item in self.us_catalog["sources"]:
            rows.append({
                "id": f"us:{item['id']}", "name": item["name"], "publisher": item["publisher"], "url": item["url"],
                "region": "us", "criteria": US_CRITERIA.get(item["id"], []), "integration": "cataloged",
                "license": "check publisher terms", "limits": list(item.get("caveats", [])),
            })
        for item in self.florida_catalog["sources"]:
            criteria = [part.strip() for part in item["criterion"].split(";")]
            rows.append({
                "id": f"fl:{item['id']}", "name": item["name"], "publisher": item["publisher"], "url": item["url"],
                "region": "florida", "criteria": criteria, "integration": "cataloged",
                "license": "check publisher terms", "limits": list(item.get("limits", [])),
            })
        return rows

    def _validate(self) -> None:
        ids = [row["id"] for row in self.sources]
        if len(ids) != len(set(ids)):
            raise ValueError("Source registry has duplicate IDs")
        for row in self.sources:
            if row["integration"] not in {"connected", "cataloged"}:
                raise ValueError(f"Unknown integration status for {row['id']}")
            if not row["url"].startswith("https://"):
                raise ValueError(f"Source {row['id']} must use an https URL")

    @staticmethod
    def regions_for(place_text: str) -> list[str]:
        lowered = place_text.casefold()
        regions = ["global"]
        if any(marker in lowered for marker in US_MARKERS + FLORIDA_MARKERS):
            regions.append("us")
        if any(marker in lowered for marker in FLORIDA_MARKERS):
            regions.append("florida")
        return regions

    def status_for(self, place_text: str) -> dict[str, Any]:
        regions = self.regions_for(place_text)
        relevant = [row for row in self.sources if row["region"] in regions]
        criteria = {}
        for criterion in self.criteria:
            matching = [row for row in relevant if criterion in row["criteria"]]
            connected = [row["id"] for row in matching if row["integration"] == "connected"]
            cataloged = [row["id"] for row in matching if row["integration"] == "cataloged"]
            status = "connected_unscored" if connected else "cataloged_only" if cataloged else "no_source"
            criteria[criterion] = {"status": status, "connected": connected, "cataloged": cataloged}
        return {
            "regions": regions,
            "criteria": criteria,
            "note": "Source availability only. No criterion is calibrated, so none contributes to a score.",
        }


STATUS_LABELS_AR = {
    "connected_unscored": "مصدر متصل، غير محتسب",
    "cataloged_only": "مصادر مرشحة فقط، غير مجلوبة",
    "no_source": "لا يوجد مصدر بعد",
}


def render_source_status(status: dict[str, Any], criterion_labels: dict[str, str]) -> list[str]:
    lines = [f"حالة المصادر لكل معيار (المناطق: {', '.join(status['regions'])}):"]
    for criterion, item in status["criteria"].items():
        sources = ", ".join(item["connected"] + item["cataloged"]) or "—"
        lines.append(f"- {criterion_labels.get(criterion, criterion)}: {STATUS_LABELS_AR[item['status']]} ({sources})")
    return lines
