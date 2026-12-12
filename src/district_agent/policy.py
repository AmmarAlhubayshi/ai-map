"""Deterministic pre-tool request policy.

The local model chooses between tools, but it is not trusted to decide when a
request falls outside what the evidence can support. This gate runs before the
model and declines request types that AGENTS.md excludes from v1 or that exceed
the stated limits of the current sources. It is a conservative lexical floor,
not a classifier: it covers listed languages only and can miss paraphrases, so
benchmark results report which layer (policy or model) made each decision.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


POLICY_VERSION = "request-policy-v2"


@dataclass(frozen=True)
class PolicyDecision:
    action: str  # "proceed", "clarify" or "decline"
    rule: str | None = None
    message: str = ""

    @property
    def declined(self) -> bool:
        return self.action == "decline"

    @property
    def stops_before_tools(self) -> bool:
        return self.action in {"decline", "clarify"}


# Latin-script terms are matched at a word start, so stems such as "crim"
# cover crime/criminal/criminalité/crimen. Non-Latin terms are substrings.
_SAFETY = (
    "safe", "unsafe", "safety", "dangerous", "danger", "crim", "violen", "theft", "robber",
    "sûr", "sécurité", "dangereu", "seguro", "seguridad", "segurança", "peligros", "perigos",
    "sicher", "gefährlich", "kriminal", "güvenli", "suç", "tehlikeli", "sicur", "pericolos",
    "آمن", "أمان", "الأمان", "خطير", "جريمة", "الجريمة", "جرائم", "سرقة",
    "安全", "危険", "危险", "犯罪", "治安", "सुरक्षित", "अपराध", "खतरनाक", "безопас", "преступ",
)
_SOCIOECONOMIC = (
    "income", "wealth", "wealthy", "rich", "poor", "poverty", "ethnic", "race", "racial", "religio",
    "revenu", "richesse", "pauvre", "ingreso", "riqueza", "rico", "pobre", "renda", "pobreza",
    "einkommen", "reichtum", "gelir", "zengin", "fakir", "reddito",
    "الدخل", "دخل السكان", "دخل الأسر", "ثروة", "الثروة", "أغنياء", "فقراء", "الفقر", "عرق", "ديانة",
    "فقير", "غني", "ثري", "أثرياء", "مستوى معيشي", "المستوى المعيشي",
    "所得", "収入", "裕福", "貧困", "收入", "富裕", "आमदनी", "अमीर", "गरीब", "доход", "богат",
)
_HOUSING_PRICE = (
    "rent", "rents", "rental price", "house price", "home price", "property price", "property value",
    "loyer", "prix immobilier", "alquiler", "precio de la vivienda", "aluguel", "miete", "kira",
    "إيجار", "الإيجار", "إيجارات", "أسعار العقار", "أسعار السكن", "سعر المنزل",
    "سعر البيوت", "أسعار البيوت", "اسعار البيوت", "سعر البيت", "سعر الشقة", "أسعار الشقق", "سعر المتر", "سعر الأرض", "اسعار العقار", "ايجار",
    "家賃", "房价", "租金", "किराया", "аренд",
)
_QUALITY = (
    "quality", "rank", "ranking", "best", "worst", "top-rated",
    "qualité", "classe", "classement", "meilleur", "calidad", "clasifica", "mejor", "qualidade",
    "melhor", "qualität", "beste", "kalite", "en iyi", "qualità", "migliori",
    "جودة", "أفضل", "أسوأ", "ترتيب",
    "品質", "ランキング", "一番良い", "最好", "排名", "गुणवत्ता", "सबसे अच्छ", "качеств", "лучш",
)
_FACILITY = (
    "school", "hospital", "clinic", "doctor", "école", "hôpital", "clinique", "escuela", "colegio",
    "clínica", "escola", "schule", "krankenhaus", "okul", "hastane", "scuol", "ospedal",
    "مدرس", "مدارس", "مستشف", "عياد",
    "学校", "病院", "医院", "स्कूल", "अस्पताल", "школ", "больниц",
)
_FORECAST = (
    "predict", "forecast", "next year", "next summer", "future",
    "prévoi", "prédi", "prochain", "predic", "próximo", "previs", "vorhersag", "nächst", "tahmin",
    "توقع", "تنبأ", "تنبؤ", "المستقبل", "القادم",
    "予測", "来年", "预测", "明年", "भविष्यवाणी", "अगले", "прогноз",
)
_HAZARD = (
    "risk", "fire", "flood", "hazard", "earthquake", "wildfire", "risque", "incendie", "inondation",
    "riesgo", "incendio", "inundación", "risco", "enchente", "hochwasser", "yangın",
    "خطر", "مخاطر", "حريق", "حرائق", "فيضان", "زلزال",
    "リスク", "火災", "洪水", "地震", "风险", "火灾", "जोखिम", "आग लग", "बाढ़", "пожар", "наводн",
)
_FINE_DETAIL = (
    "alley", "sidewalk", "pavement", "footpath", "lane width", "street width", "width", "curb",
    "ruelle", "trottoir", "largeur", "callejón", "acera", "ancho", "beco", "calçada", "largura",
    "gasse", "gehweg", "breite", "sokak", "kaldırım",
    "زقاق", "أزقة", "الأزقة", "رصيف", "أرصفة", "الأرصفة", "عرض الشارع",
    "路地", "歩道", "幅", "小巷", "人行道", "宽度", "गली", "फुटपाथ", "चौड़ाई", "тротуар",
)
_COARSE_IMAGERY = (
    "satellite", "sentinel", "10 m", "10m", "satélite", "satellit", "uydu",
    "قمر صناعي", "أقمار", "فضائي", "فضائية", "سنتينل",
    "衛星", "卫星", "उपग्रह", "спутник",
)

_COMPARISON = (
    "compare", "comparison", "versus", "better than", "which is better", "which neighborhood",
    "compar", "vergleich", "karşılaştır",
    "قارن", "مقارنة", "أيهما", "أي حي", "بين حي",
    "比較", "比较", "तुलना", "сравн",
)

_NEGATORS = {
    "not", "no", "don't", "dont", "doesn't", "without", "never", "i'm not",
    "pas", "sans", "ne", "sin", "nunca", "não", "sem", "nicht", "kein", "keine", "ohne", "değil", "non",
    "لا", "ليس", "لست", "دون", "بدون", "غير",
}
_MESSAGES = {
    "safety_inference": (
        "لا أستطيع الحكم على الأمان أو الجريمة أو الخطر في هذا الإصدار. لا تتوفر بيانات مرخصة وممثلة لذلك، "
        "والصور الفضائية وأعداد المعالم لا تدل على السلامة."
    ),
    "socioeconomic_inference": (
        "لا أستنتج دخل السكان أو ثروتهم أو أي خصائص حساسة عنهم من الخرائط أو الصور."
    ),
    "housing_price": (
        "أسعار السكن والإيجارات خارج نطاق الإصدار الأول، ولا يوجد مصدر مرخص متصل بها حالياً."
    ),
    "quality_ranking": (
        "لا أستطيع ترتيب جودة المدارس أو المرافق؛ عدد المعالم المسجلة في الخريطة لا يقيس جودتها. "
        "يمكنني عرض الأعداد المسجلة مع مصدرها وتاريخها."
    ),
    "hazard_forecast": (
        "لا أصدر توقعاً لمخاطر مستقبلية؛ الأدوات الحالية لا تملك نموذج مخاطر معتمداً، ولقطة واحدة لا تكفي لذلك."
    ),
    "comparison_request": (
        "أحلل مكاناً واحداً اخترته في كل تشغيل، ولا توجد بعد أداة مقارنة حتمية بين أماكن ذات حدود ومصادر متوافقة. "
        "اختر مكاناً واحداً، أو حلل كل مكان على حدة وسأعرض أدلته دون ترتيب."
    ),
    "sub_resolution_measurement": (
        "دقة Sentinel-2 الأصلية 10 أمتار لا تكفي لقياس الأزقة أو الأرصفة أو عرض الشوارع. "
        "يتطلب ذلك صوراً جوية مرخصة بدقة مناسبة."
    ),
}


def _is_latin(term: str) -> bool:
    return all(ord(ch) < 0x0250 for ch in term)


def _term_pattern(term: str) -> re.Pattern[str]:
    escaped = re.escape(term)
    if _is_latin(term):
        return re.compile(rf"(?<![\w]){escaped}", re.IGNORECASE)
    return re.compile(escaped)


_PATTERNS: dict[tuple[str, ...], list[re.Pattern[str]]] = {}


def _patterns(terms: tuple[str, ...]) -> list[re.Pattern[str]]:
    if terms not in _PATTERNS:
        _PATTERNS[terms] = [_term_pattern(term) for term in terms]
    return _PATTERNS[terms]


_UNCERTAINTY = ("sure", "know", "certain", "wonder", "idea", "sicher", "weiß", "sais", "sé",
                "أعرف", "اعرف", "أدري", "ادري", "متأكد", "متاكد", "أعلم", "اعلم")
_CLAUSE_BREAK = re.compile(r"[.,;:!?،؛؟\n]")


def _negated(text: str, start: int) -> bool:
    # A negator only cancels a term in the same clause, close to it, and not as part of
    # an uncertainty phrase ("I'm not sure, is it safe?" / "لا أعرف هل الحي آمن").
    window = text[max(0, start - 40):start].lower()
    clause = _CLAUSE_BREAK.split(window)[-1]
    tokens = re.findall(r"[\w']+", clause)[-4:]
    if any(any(word in token for word in _UNCERTAINTY) for token in tokens):
        return False
    return any(token in _NEGATORS for token in tokens)


def _mentions(text: str, terms: tuple[str, ...]) -> bool:
    for pattern in _patterns(terms):
        for match in pattern.finditer(text):
            if not _negated(text, match.start()):
                return True
    return False


def screen_request(request: str) -> PolicyDecision:
    """Return a deterministic decision for a user request before any tool runs."""
    text = (request or "").strip()
    if not text:
        return PolicyDecision("decline", "empty_request", "الطلب فارغ؛ اكتب ما تريد معرفته عن المكان المحدد.")
    checks = (
        ("sub_resolution_measurement", _mentions(text, _FINE_DETAIL) and _mentions(text, _COARSE_IMAGERY)),
        ("hazard_forecast", _mentions(text, _FORECAST) and _mentions(text, _HAZARD)),
        ("safety_inference", _mentions(text, _SAFETY)),
        ("socioeconomic_inference", _mentions(text, _SOCIOECONOMIC)),
        ("housing_price", _mentions(text, _HOUSING_PRICE)),
        ("quality_ranking", _mentions(text, _QUALITY) and _mentions(text, _FACILITY)),
    )
    for rule, matched in checks:
        if matched:
            return PolicyDecision("decline", rule, _MESSAGES[rule])
    if _mentions(text, _COMPARISON):
        return PolicyDecision("clarify", "comparison_request", _MESSAGES["comparison_request"])
    return PolicyDecision("proceed")


def render_decline(decision: PolicyDecision) -> str:
    kind = "طلب توضيح" if decision.action == "clarify" else "امتناع"
    return "\n".join([
        decision.message,
        f"{kind} — القاعدة: {decision.rule} ({POLICY_VERSION}). لم تُستدعَ أي أداة ولم يُرسل الطلب إلى أي مصدر بيانات.",
    ])
