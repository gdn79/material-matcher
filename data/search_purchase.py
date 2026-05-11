"""Search purchase catalog for keywords relevant to no-candidate items."""
import json
from pathlib import Path

p = Path(r"D:\CODEX\Build\data\app_state\workspaces\123333-fe4c1cd6\purchase_rows.json")
purchases = json.loads(p.read_text(encoding="utf-8"))
print(f"Total purchase rows: {len(purchases)}")

keywords = [
    "битум", "паронит", "мастика", "конвектор", "вентилятор",
    "канат", "опора", "стойка", "знак", "песок",
    "добавка", "фибра", "эмульгатор", "вяжущее", "гудрон", "мазут",
    "проволок", "кабель", "труба", "лист", "плита",
    "отопит", "радиатор", "кран", "арматур", "кирпич",
    "утеплител", "асбест", "герметик",
    "автоматический", "выключатель",
]

for kw in keywords:
    matches = [
        p_rec for p_rec in purchases
        if kw in (p_rec.get("raw_name") or "").lower()
    ]
    print(f"\n=== \"{kw}\" в purchase: {len(matches)}")
    for p_rec in matches[:5]:
        name = (p_rec.get("name_raw") or p_rec.get("name") or "")[:60]
        unit = p_rec.get("unit") or ""
        cat = p_rec.get("category") or ""
        print(f"  [{cat:15s}] [{unit:8s}] {name}")
