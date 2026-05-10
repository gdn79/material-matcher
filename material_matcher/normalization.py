from __future__ import annotations

import re


STOP_WORDS = {
    "для",
    "из",
    "на",
    "по",
    "и",
    "или",
    "с",
    "со",
    "в",
    "во",
    "тип",
    "марка",
    "материал",
}

REPLACEMENTS = {
    "ё": "е",
    "мм2": "мм2",
    "кв.мм": "мм2",
    "кв мм": "мм2",
    "м2": "м2",
    "м3": "м3",
    "гост ": "гост",
    "ту ": "ту",
    "d ": "d",
}

SYNONYMS = {
    "провод": "кабель",
    "кабеля": "кабель",
    "кабельнг": "кабель",
    "кабель-нг": "кабель",
    "трубка": "труба",
    "кирпичей": "кирпич",
    "цементный": "цемент",
    "цемента": "цемент",
    "бетонная": "бетон",
    "арматурная": "арматура",
    "листовой": "лист",
    "гклв": "гкл",
    "гипсокартон": "гкл",
    "гипсокартонный": "гкл",
    "гипсоволокнистый": "гвл",
    "шпатлевка": "шпаклевка",
    "шпатлевкаи": "шпаклевка",
    "шпатлёвка": "шпаклевка",
    "шпаклевка": "шпаклевка",
    "шпаклевочная": "шпаклевка",
    "грунт": "грунтовка",
    "грунтовочная": "грунтовка",
    "штукатурная": "штукатурка",
    "клеевая": "клей",
    "клеевой": "клей",
    "праймер": "грунтовка",
}


def normalize_text(value: str) -> str:
    text = value.lower().strip()
    for source, target in REPLACEMENTS.items():
        text = text.replace(source, target)
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    text = re.sub(r"[\"'`]", " ", text)
    text = re.sub(r"[(),;:]+", " ", text)
    text = re.sub(r"(?<=\d)\s*[xх*]\s*(?=\d)", "x", text)
    text = re.sub(r"(?<=\d)\s*мм\b", "мм", text)
    text = re.sub(r"(?<=\d)\s*см\b", "см", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def tokenize(text: str) -> tuple[str, ...]:
    parts = re.split(r"[\s/\\|-]+", text)
    tokens: list[str] = []
    for part in parts:
        if not part or part in STOP_WORDS:
            continue
        tokens.append(SYNONYMS.get(part, part))
    return tuple(tokens)
