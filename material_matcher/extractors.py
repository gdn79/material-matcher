from __future__ import annotations

import re
from dataclasses import replace

from .models import MaterialRecord
from .normalization import normalize_text, tokenize

KIND_PATTERNS = {
    "labor": (
        "затраты труда",
        "оплата труда",
        "заработная плата",
        "фот",
        "фонд оплаты труда",
        "рабочих-строителей",
        "трудозатраты",
    ),
    "machine": (
        "эксплуатация машин",
        "машинистов",
        "маш.-ч",
        "машин",
        "кран",
        "подъемник",
        "автогидроподъемник",
        "автомобили бортовые",
        "преобразователи сварочные",
        "аппарат для газовой сварки",
        "машины шлифовальные",
        "перфоратор электрический",
        "вибратор поверхностный",
    ),
    "summary": (
        "итого",
        "всего",
        "объем:",
        "объём:",
        "накладные расходы",
        "сметная прибыль",
        "расходы по",
        "коэффициент",
        "коэфф.",
        "материальные ресурсы",
        "строительные работы",
        "прямые затраты",
        "в том числе",
        "временные здания",
        "зимнее удорожание",
    ),
    "work": (
        "прокладка",
        "прокладывание",
        "устройство",
        "установка",
        "монтаж",
        "демонтаж",
        "разборка",
        "сборка",
        "бурение",
        "сверление",
        "затягивание",
        "крепление",
        "присоединение",
        "подключение",
        "герметизация",
        "окраска",
        "штукатурка",
        "шпатлевка",
        "шпаклевка",
        "облицовка",
        "изоляция",
        "утепление",
        "укладка",
        "засыпка",
        "разработка грунта",
        "отбор",
        "наблюдения",
        "испытание",
        "испытания",
        "измерение",
        "измерения",
        "определение",
        "определения",
        "анализ",
        "очистка",
        "ремонт",
        "работ",
    ),
}

CATEGORY_KEYWORDS = {
    "цемент": "cement",
    "бетон": "concrete",
    "раствор": "mortar",
    "штукатурка": "plaster",
    "шпаклевка": "putty",
    "шпатлевка": "putty",
    "грунтовка": "primer",
    "клей": "adhesive",
    "пескобетон": "sand_concrete",
    "кирпич": "brick",
    "арматура": "rebar",
    "кабель": "cable",
    "провод": "cable",
    "кабельканал": "cable",
    "труба": "pipe",
    "трубка": "pipe",
    "трубопровод": "pipe",
    "гофра": "pipe",
    "фитинг": "fitting",
    "муфта": "fitting",
    "переход": "fitting",
    "тройник": "fitting",
    "отвод": "fitting",
    "заглушка": "fitting",
    "фланец": "fitting",
    "гкл": "drywall",
    "гвл": "fiber_sheet",
    "лист": "sheet",
    "плита": "sheet",
    "фанера": "sheet",
    "шифер": "sheet",
    "хризотилцементный": "sheet",
    "фиброцементный": "sheet",
    "асбест": "insulation",
    "шнур": "cord",
    "краска": "paint",
    "эмаль": "paint",
    "утеплител": "insulation",
    "теплоизоляци": "insulation",
    "звукоизоляци": "sound_insulation",
    "пенополистирол": "insulation",
    "минват": "insulation",
    "вата": "insulation",
    "xps": "insulation",
    "цилиндр": "insulation",
    "доска": "timber",
    "брус": "timber",
    "рейка": "timber",
    "лесоматериал": "timber",
    "пиломатериал": "timber",
    "дверь": "door",
    "окно": "window",
    "светильник": "lighting",
    "лампа": "lighting",
    "розетка": "electrical",
    "выключатель": "electrical",
    "автомат": "electrical",
    "рубильник": "electrical",
    "пускатель": "electrical",
    "контактор": "electrical",
    "щит": "electrical",
    "счетчик": "electrical",
    "радиатор": "heating",
    "конвектор": "heating",
    "кран": "valve",
    "задвижка": "valve",
    "вентиль": "valve",
    "клапан": "valve",
    "смеситель": "plumbing",
    "унитаз": "plumbing",
    "раковина": "plumbing",
    "ванна": "plumbing",
    "герметик": "sealant",
    "мастика": "sealant",
    "битум": "sealant",
    "лента": "tape",
    "пленка": "film",
    "рубероид": "roofing",
    "черепица": "roofing",
    "профнастил": "roofing",
    "панель": "panel",
    "плитка": "tile",
    "керамический": "tile",
    "плинтус": "trim",
    "наличник": "trim",
    "уголок": "metal_profile",
    "швеллер": "metal_profile",
    "балка": "metal_profile",
    "профиль": "profile",
    "воздуховод": "duct",
    "вентилятор": "ventilation",
    "вентиляци": "ventilation",
    "канат": "rope",
    "проволок": "wire",
    "опора": "support",
    "стойка": "support",
    "знак": "road_sign",
    "песок": "aggregate",
    "щебен": "aggregate",
    "отсев": "aggregate",
    "паронит": "gasket",
    "добавка": "additive",
    "фибра": "additive",
    "волокно": "additive",
    "эмульгатор": "additive",
    "вяжущее": "binder",
    "гудрон": "binder",
    "мазут": "fuel",
}

CATEGORY_PRIORITY = (
    ("доска", "timber"),
    ("брус", "timber"),
    ("швеллер", "metal_profile"),
    ("уголок", "metal_profile"),
    ("арматура", "rebar"),
    ("кабель", "cable"),
    ("провод", "cable"),
    ("труба", "pipe"),
    ("трубка", "pipe"),
    ("гофра", "pipe"),
    ("фитинг", "fitting"),
    ("муфта", "fitting"),
    ("дверь", "door"),
    ("окно", "window"),
    ("радиатор", "heating"),
    ("конвектор", "heating"),
    ("светильник", "lighting"),
    ("шифер", "sheet"),
    ("фанера", "sheet"),
    ("гкл", "drywall"),
    ("гвл", "fiber_sheet"),
    ("лист", "sheet"),
    ("плита", "sheet"),
    ("панель", "panel"),
    ("плитка", "tile"),
    ("кран", "valve"),
    ("задвижка", "valve"),
    ("вентиль", "valve"),
    ("клапан", "valve"),
    ("смеситель", "plumbing"),
    ("утеплитель", "insulation"),
    ("теплоизоляционный", "insulation"),
    ("цилиндр", "insulation"),
    ("звукоизоляционный", "sound_insulation"),
    ("шнур", "cord"),
    ("асбестовый", "insulation"),
    ("пенополистирол", "insulation"),
    ("минвата", "insulation"),
    ("вата", "insulation"),
    ("xps", "insulation"),
    ("штукатурка", "plaster"),
    ("шпаклевка", "putty"),
    ("грунтовка", "primer"),
    ("клей", "adhesive"),
    ("пескобетон", "sand_concrete"),
    ("цемент", "cement"),
    ("бетон", "concrete"),
    ("раствор", "mortar"),
    ("кирпич", "brick"),
    ("эмаль", "paint"),
    ("краска", "paint"),
    ("герметик", "sealant"),
    ("мастика", "sealant"),
    ("битум", "sealant"),
    ("вентилятор", "ventilation"),
    ("канат", "rope"),
    ("проволока", "wire"),
    ("проволок", "wire"),
    ("опора", "support"),
    ("стойка", "support"),
    ("знак", "road_sign"),
    ("песок", "aggregate"),
    ("щебень", "aggregate"),
    ("отсев", "aggregate"),
    ("паронит", "gasket"),
    ("добавка", "additive"),
    ("фибра", "additive"),
    ("волокно", "additive"),
    ("вяжущее", "binder"),
)

MATERIAL_HINTS = (
    "кабель",
    "провод",
    "труба",
    "трубка",
    "гофрирован",
    "гофра",
    "муфта",
    "короб",
    "лоток",
    "розетка",
    "выключатель",
    "автомат",
    "щит",
    "патч",
    "маркер",
    "крепеж",
    "дюбель",
    "саморез",
    "болт",
    "гайка",
    "шайба",
    "лента",
    "пленка",
    "плита",
    "лист",
    "гкл",
    "гвл",
    "цемент",
    "бетон",
    "раствор",
    "грунтовка",
    "краска",
    "эмаль",
    "шпаклев",
    "штукатур",
    "утеплител",
    "пенополистирол",
    "фанера",
    "кирпич",
    "арматур",
    "смесь",
    "клей",
    "каска",
)

WORK_PREFIXES = (
    "устройство ",
    "установка ",
    "монтаж ",
    "демонтаж ",
    "разборка ",
    "сборка ",
    "прокладка ",
    "бурение ",
    "затягивание ",
    "отбор ",
    "наблюдения ",
    "испытание ",
    "испытания ",
    "измерение ",
    "измерения ",
    "определение ",
    "определения ",
    "анализ ",
    "очистка ",
    "ремонт ",
)

MATERIAL_UNITS = {
    "кг",
    "т",
    "шт",
    "м",
    "м2",
    "м3",
    "л",
    "упак",
    "уп",
    "рул",
    "компл",
    "комплект",
    "пач",
    "пар",
}

WORK_UNITS = {
    "чел.час",
    "чел-ч",
    "маш.-ч",
    "%",
    "100 м",
    "100 м2",
    "100 м3",
    "100 шт",
    "1 выработка",
    "1 образец",
    "1 проба",
}

BRAND_PATTERNS = (
    re.compile(r"\bм\d{2,4}\b"),
    re.compile(r"\bа\d{1,3}\b"),
    re.compile(r"\bвр[- ]?1\b"),
    re.compile(r"\bввгнг[-a-z0-9]*\b"),
    re.compile(r"\bпвс\b"),
    re.compile(r"\bcm\s?\d+\b"),
    re.compile(r"\bct\s?\d+\b"),
    re.compile(r"\bm\d{3}\b"),
    re.compile(r"\bxps\b"),
    re.compile(r"\brotband\b"),
)

GOST_PATTERN = re.compile(r"\b(?:гост|ту)\s?-?\s?[\d./-]+\b")
DIMENSION_PATTERN = re.compile(r"\b\d+(?:[.,]\d+)?x\d+(?:[.,]\d+)?(?:x\d+(?:[.,]\d+)?)?\b")
DIAMETER_PATTERN = re.compile(r"\b(?:d|ø|ф)?\s?(\d+(?:[.,]\d+)?)\s?мм\b")
THICKNESS_PATTERN = re.compile(r"\b(\d+(?:[.,]\d+)?)\s?мм\b")
CABLE_SECTION_PATTERN = re.compile(r"\b\d+x\d+(?:[.,]\d+)?\b")
VOLTAGE_PATTERN = re.compile(r"\b\d{2,4}\s?в\b")
NUMERIC_TOKEN_PATTERN = re.compile(r"\d+(?:[.,]\d+)?")


def enrich_record(record: MaterialRecord) -> MaterialRecord:
    normalized = normalize_text(record.raw_name)
    tokens = tokenize(normalized)
    unit = (record.unit or _detect_unit(normalized) or "").lower()
    category = _detect_category(tokens)
    kind = _detect_kind(normalized, unit, tokens, category)
    brand = _first_match(BRAND_PATTERNS, normalized)
    gost = _normalize_match(GOST_PATTERN.search(normalized))
    size_tokens = tuple(DIMENSION_PATTERN.findall(normalized))
    diameter = _to_float_from_match(DIAMETER_PATTERN.search(normalized))
    thickness = _extract_thickness(normalized, category)
    cable_section = _normalize_match(CABLE_SECTION_PATTERN.search(normalized)) if category == "cable" else None
    voltage = _normalize_match(VOLTAGE_PATTERN.search(normalized))
    numeric_tokens = tuple(NUMERIC_TOKEN_PATTERN.findall(normalized))

    return replace(
        record,
        unit=unit or None,
        normalized_name=normalized,
        kind=kind,
        category=category,
        brand=brand,
        gost=gost,
        size_tokens=size_tokens,
        diameter_mm=diameter,
        thickness_mm=thickness,
        cable_section=cable_section,
        voltage=voltage,
        tokens=tokens,
        numeric_tokens=numeric_tokens,
    )


def _detect_kind(
    normalized: str,
    unit: str,
    tokens: tuple[str, ...],
    category: str | None,
) -> str:
    for kind in ("labor", "machine", "summary"):
        if any(pattern in normalized for pattern in KIND_PATTERNS[kind]):
            return kind

    if unit in {"чел.час", "чел-ч", "челчас"}:
        return "labor"
    if "маш" in unit:
        return "machine"
    if unit in {"%", "коэфф."}:
        return "summary"

    if any(normalized.startswith(prefix) for prefix in WORK_PREFIXES):
        return "work"
    if any(pattern in normalized for pattern in KIND_PATTERNS["work"]):
        if not _looks_like_material(normalized, unit, tokens, category):
            return "work"

    if _looks_like_material(normalized, unit, tokens, category):
        return "material"

    return "work"


def _looks_like_material(
    normalized: str,
    unit: str,
    tokens: tuple[str, ...],
    category: str | None,
) -> bool:
    token_set = set(tokens)

    if category is not None:
        return True
    if unit in WORK_UNITS:
        return False
    if unit in MATERIAL_UNITS:
        return True
    if any(hint in normalized for hint in MATERIAL_HINTS):
        return True
    if any(token in CATEGORY_KEYWORDS for token in token_set):
        return True
    if DIMENSION_PATTERN.search(normalized) and any(
        hint in normalized for hint in ("кабель", "лист", "труба", "гкл", "гвл", "плита", "фанера")
    ):
        return True
    return False


def _detect_category(tokens: tuple[str, ...]) -> str | None:
    token_set = set(tokens)
    # Exact match first (CATEGORY_PRIORITY is ordered by specificity)
    for keyword, category in CATEGORY_PRIORITY:
        if keyword in token_set:
            return category
    for token in tokens:
        if token in CATEGORY_KEYWORDS:
            return CATEGORY_KEYWORDS[token]
    # Substring fallback: keyword in token (handles morphological forms)
    for token in tokens:
        tl = token.lower()
        for keyword, category in CATEGORY_KEYWORDS.items():
            if keyword in tl:
                return category
    return None


def _first_match(patterns: tuple[re.Pattern[str], ...], text: str) -> str | None:
    for pattern in patterns:
        match = pattern.search(text)
        if match:
            return match.group(0).replace(" ", "")
    return None


def _normalize_match(match: re.Match[str] | None) -> str | None:
    if not match:
        return None
    return match.group(0).replace(" ", "").replace(",", ".")


def _to_float_from_match(match: re.Match[str] | None) -> float | None:
    if not match:
        return None
    return float(match.group(1).replace(",", "."))


def _extract_thickness(text: str, category: str | None) -> float | None:
    if category not in {"drywall", "sheet", "pipe", "fiber_sheet"}:
        return None
    match = THICKNESS_PATTERN.search(text)
    if not match:
        return None
    return float(match.group(1).replace(",", "."))


def _detect_unit(text: str) -> str | None:
    for unit in ("кг", "т", "шт", "м", "м2", "м3", "л", "упак", "уп", "рул"):
        if re.search(rf"\b{re.escape(unit)}\b", text):
            return unit
    return None
