"""Badge engine (server edition), mirroring web/badges.js.

Both editions are checked against data/evaluation/badge_cases_v1.json. A badge certifies a
measured fact against a published threshold (WHO, UN SDG 11.2.1, 15-minute city practice);
it is not a quality score, and sparse mapping never counts as a failure.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

STANDARD_PATH = Path(__file__).with_name("badge_standard_v1.json")
SEVERITY = {"none": 0, "insufficient_data": 1, "bronze": 2, "silver": 3, "gold": 4}
TIER_AR = {"gold": "ذهبي", "silver": "فضي", "bronze": "برونزي", "none": "لم يتحقق", "insufficient_data": "بيانات غير كافية"}


def load_standard(path: Path = STANDARD_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _fmt(value: float) -> str:
    # Match JavaScript number formatting: 66.0 -> "66", 30.8 -> "30.8".
    return str(int(value)) if float(value).is_integer() else str(value)


def _single(defn: dict[str, Any], indicators: dict[str, Any], standard: dict[str, Any]) -> dict[str, Any]:
    ind = indicators.get(defn["indicator"]) or {}
    share = (ind.get("share_by_radius_m") or {}).get(str(defn["radius_m"]))
    base = {"id": defn["id"], "label": defn["label"], "icon": defn["icon"], "criterion": defn["criterion"],
            "value": share, "radius_m": defn["radius_m"]}
    label, radius = defn["label"], defn["radius_m"]
    if not isinstance(share, (int, float)) or isinstance(share, bool):
        return {**base, "value": None, "tier": "insufficient_data", "reason": f"{label}: لا توجد عينة مقاسة."}
    tiers = standard["tiers"]
    for index, tier in enumerate(tiers):
        if share >= tier["min_share"]:
            better = tiers[index - 1] if index > 0 else None
            reason = (f"{label}: {_fmt(share)}% من مساحة الحي ضمن {radius} م؛ الوسام {better['label']} يتطلب {better['min_share']}%."
                      if better else None)
            return {**base, "tier": tier["id"], "reason": reason}
    mapped = ind.get("mapped_count") or 0
    if mapped < standard["min_features_for_negative"]:
        return {**base, "tier": "insufficient_data",
                "reason": f"{label}: {mapped} معالم فقط مسجلة؛ قلة الرسم لا تثبت غياب الخدمة، فلا يُحكم بالرسوب."}
    return {**base, "tier": "none",
            "reason": f"{label}: {_fmt(share)}% فقط من مساحة الحي ضمن {radius} م (البرونزي يتطلب {tiers[-1]['min_share']}%)."}


def _by_count(count: int, gold: int, silver: int, bronze: int) -> str:
    return "gold" if count >= gold else "silver" if count >= silver else "bronze" if count >= bronze else "none"


def compute_badges(indicators: dict[str, Any], standard: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    standard = standard or load_standard()
    out: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    for defn in standard["badges"]:
        head = {"id": defn["id"], "label": defn["label"], "icon": defn["icon"], "criterion": defn["criterion"]}
        if "indicator" in defn:
            badge = _single(defn, indicators, standard)
        elif "composite" in defn:
            parts = [by_id[i] for i in defn["composite"]]
            strong = sum(1 for b in parts if b["tier"] in {"gold", "silver"})
            tier = _by_count(strong, 5, 4, 3)
            if tier == "none" and any(b["tier"] == "insufficient_data" for b in parts):
                tier = "insufficient_data"
            weak = [b["label"] for b in parts if b["tier"] not in {"gold", "silver"}]
            badge = {**head, "value": strong, "tier": tier,
                     "reason": f"{defn['label']}: {strong} من 5 خدمات بمستوى فضي أو أعلى؛ الأضعف: {'، '.join(weak)}." if weak else None}
        else:
            minimum = standard["min_features_for_negative"]
            mapped = sum(1 for i in indicators.values() if isinstance(i, dict) and (i.get("mapped_count") or 0) >= minimum)
            badge = {**head, "value": mapped, "tier": _by_count(mapped, 5, 4, 3),
                     "reason": f"{defn['label']}: {mapped} من 5 فئات فيها {minimum} معالم مسجلة على الأقل؛ النتائج الأخرى أقل يقيناً."
                     if mapped < 5 else None}
        by_id[defn["id"]] = badge
        out.append(badge)
    return out


def badge_summary(badges: list[dict[str, Any]]) -> dict[str, Any]:
    earned = [b for b in badges if b["tier"] in {"gold", "silver", "bronze"}]
    reasons = [b["reason"] for b in sorted((b for b in badges if b["reason"]), key=lambda b: SEVERITY[b["tier"]])]
    return {"earned": len(earned), "total": len(badges), "gold": sum(b["tier"] == "gold" for b in badges), "reasons": reasons}
