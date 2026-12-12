from __future__ import annotations

import base64
import hashlib
import json
import math
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any, Protocol


OBSERVABLE_FEATURES = {
    "vegetation_canopy",
    "water_surface",
    "building_footprint_pattern",
    "impervious_surface_pattern",
    "street_network_pattern",
    "large_open_space_pattern",
}
OBSERVATION_STATES = {"visible", "not_confirmed", "not_assessable"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_OBSERVATIONS = 32
MAX_LIMITATIONS = 20
MAX_NOTE_CHARS = 500


@dataclass(frozen=True)
class ImageEvidenceMetadata:
    source_name: str
    source_url: str
    acquired_on: str
    resolution_m: float
    bbox_wgs84: tuple[float, float, float, float]
    license: str
    attribution: str

    def validate(self) -> None:
        if not self.source_name.strip() or not self.source_url.startswith("https://"):
            raise ValueError("Image source name and HTTPS source URL are required")
        try:
            date.fromisoformat(self.acquired_on)
        except ValueError as exc:
            raise ValueError("Image acquisition date must use YYYY-MM-DD") from exc
        if not math.isfinite(self.resolution_m) or self.resolution_m <= 0:
            raise ValueError("Image resolution must be positive")
        if len(self.bbox_wgs84) != 4:
            raise ValueError("Image bbox must contain west, south, east, north")
        west, south, east, north = self.bbox_wgs84
        if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
            raise ValueError("Image bbox is not a valid WGS84 extent")
        if not self.license.strip() or not self.attribution.strip():
            raise ValueError("Image license and attribution are required")


class VisionModel(Protocol):
    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]: ...


class NeighborhoodImageAnalyzer:
    """Turns licensed imagery into traceable visual observations, never scores."""

    def __init__(self, model: VisionModel):
        self.model = model

    def analyze(
        self,
        image: bytes,
        mime_type: str,
        metadata: ImageEvidenceMetadata,
        prior_approved_observations: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        metadata.validate()
        if not image or len(image) > MAX_IMAGE_BYTES:
            raise ValueError("Image must be non-empty and no larger than 10 MiB")
        signatures = {
            "image/jpeg": image.startswith(b"\xff\xd8\xff"),
            "image/png": image.startswith(b"\x89PNG\r\n\x1a\n"),
        }
        if mime_type not in signatures or not signatures[mime_type]:
            raise ValueError("Only correctly labeled JPEG or PNG images are accepted")

        comparable_history = []
        current_bbox = list(metadata.bbox_wgs84)
        for record in prior_approved_observations or []:
            previous = (record.get("observation") or {}).get("metadata") or {}
            try:
                same_bbox = [float(value) for value in previous.get("bbox_wgs84", [])] == current_bbox
                same_source = previous.get("source_name") == metadata.source_name
                same_resolution = abs(float(previous.get("resolution_m", 0)) / metadata.resolution_m - 1) <= 0.5
            except (TypeError, ValueError, ZeroDivisionError):
                continue
            if same_bbox and same_source and same_resolution:
                comparable_history.append({
                    "acquired_on": previous.get("acquired_on"),
                    "observations": (record.get("observation") or {}).get("observations", []),
                    "reviewer_note": record.get("reviewer_note", ""),
                })

        prompt = (
            "حلل صورة جوية/فضائية موثقة واكتب JSON فقط بالشكل "
            '{"observations":[{"feature":"...","state":"visible|not_confirmed|not_assessable",'
            '"note":"وصف لما يظهر مباشرة فقط"}],"limitations":["..."]}. '
            f"السمات المسموح وصفها فقط: {', '.join(sorted(OBSERVABLE_FEATURES))}. "
            "لا تضع درجات أو نسباً أو أوزاناً. لا تستنتج الجريمة أو السلامة أو الدخل أو جودة الحياة "
            "أو فتح الخدمات أو سهولة المشي على مستوى الرصيف. استخدم not_assessable إذا لم تسمح الدقة "
            "أو جودة الصورة بالملاحظة، وميّز بين not_confirmed وغياب الميزة واقعياً. "
            "لا تعتبر ملاحظتك حقيقة مدققة؛ أخرج ملاحظات أولية فقط. افحص أن كل ملاحظة تظهر مباشرة "
            "في البكسلات وأن دقة الصورة تدعمها. المعرفة التاريخية التالية مراجعة بشرية لكنها ليست "
            "دليلاً على الصورة الحالية؛ قارنها فقط لرصد تغير مرئي ولا تنسخها كحقيقة. "
            "بيانات الصورة: " + json.dumps(asdict(metadata), ensure_ascii=False)
            + "\nملاحظات تاريخية معتمدة ومتوافقة مكانيًا ومصدريًا فقط: "
            + json.dumps(comparable_history, ensure_ascii=False)
        )
        messages = [{
            "role": "user", "content": prompt,
            "images": [base64.b64encode(image).decode("ascii")],
        }]
        json_chat = getattr(self.model, "chat_json", None)
        response = json_chat(messages, []) if callable(json_chat) else self.model.chat(messages, [])
        content = str(response.get("content", "")).strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError("Vision model did not return valid JSON observations") from exc
        if not isinstance(parsed, dict):
            raise ValueError("Vision output must be a JSON object")
        observations = parsed.get("observations")
        limitations = parsed.get("limitations")
        if not isinstance(observations, list) or not isinstance(limitations, list):
            raise ValueError("Vision output must include observations and limitations lists")
        if len(observations) > MAX_OBSERVATIONS or len(limitations) > MAX_LIMITATIONS:
            raise ValueError("Vision output exceeds the observation or limitation count limit")
        if set(parsed) != {"observations", "limitations"}:
            raise ValueError("Vision output contains unsupported top-level fields")
        seen_features: set[str] = set()
        for item in observations:
            if not isinstance(item, dict):
                raise ValueError("Each visual observation must be an object")
            if set(item) != {"feature", "state", "note"}:
                raise ValueError("Visual observations may only contain feature, state, and note")
            if item.get("feature") not in OBSERVABLE_FEATURES:
                raise ValueError("Vision output included a feature outside the observable allowlist")
            if item.get("state") not in OBSERVATION_STATES:
                raise ValueError("Vision output included an unsupported observation state")
            feature = item["feature"]
            if feature in seen_features:
                raise ValueError("Vision output must not repeat an observable feature")
            seen_features.add(feature)
            note = item.get("note")
            if not isinstance(note, str) or len(note) > MAX_NOTE_CHARS:
                raise ValueError("Each visual observation must include a text note of at most 500 characters")
        if not all(isinstance(note, str) and len(note) <= MAX_NOTE_CHARS for note in limitations):
            raise ValueError("Vision limitations must be text")
        return {
            "image_sha256": hashlib.sha256(image).hexdigest(),
            "image_mime_type": mime_type,
            "image_bytes": len(image),
            "metadata": asdict(metadata),
            "observations": observations,
            "limitations": limitations,
            "review_status": "unreviewed",
            "scoring_eligible": False,
        }
