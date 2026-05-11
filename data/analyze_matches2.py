import json
from pathlib import Path
from collections import Counter
import sys

sys.stdout.reconfigure(encoding="utf-8")

path = Path(r"D:\CODEX\Build\data\app_state\workspaces\123333-fe4c1cd6\matches.json")
ksr_path = Path(r"D:\CODEX\Build\data\app_state\workspaces\123333-fe4c1cd6\ksr_items.json")
purchase_path = Path(r"D:\CODEX\Build\data\app_state\workspaces\123333-fe4c1cd6\purchase_rows.json")

matches = json.loads(path.read_text(encoding="utf-8"))
ksr_items = json.loads(ksr_path.read_text(encoding="utf-8"))
purchases = json.loads(purchase_path.read_text(encoding="utf-8"))

print(f"KSR items in catalog: {len(ksr_items)}")
print(f"Purchase rows: {len(purchases)}")
print()

# Map KSR codes to names
ksr_by_code = {item["ksr_code"]: item for item in ksr_items}

# Analyze no-candidate items
no_cand = [m for m in matches if len(m.get("candidates", [])) == 0]
print(f"=== БЕЗ КАНДИДАТОВ: {len(no_cand)} ===")

# Get KSR names for no-candidate items
no_cand_ksr_codes = [m["ksr_code"] for m in no_cand if m.get("ksr_code")]
no_cand_ksr = [ksr_by_code.get(code) for code in no_cand_ksr_codes]
no_cand_ksr = [k for k in no_cand_ksr if k is not None]

# Analyze units of no-candidate items
unit_counts = Counter()
for k in no_cand_ksr:
    u = k.get("unit", "") or "—"
    unit_counts[u] += 1

print("\nТОП-20 единиц измерения среди безкандидатных:")
for unit, cnt in unit_counts.most_common(20):
    pct = cnt / len(no_cand_ksr) * 100
    print(f"  [{cnt:5d} ({pct:5.1f}%)] {unit}")

# Name analysis - what kind of items have no candidates?
# Sample 20 random no-candidate names
import random
print("\nСЛУЧАЙНЫЕ 20 БЕЗ КАНДИДАТОВ:")
for k in random.sample(no_cand_ksr, min(20, len(no_cand_ksr))):
    print(f"  [{k.get('unit','?')}] {k.get('name_raw','?')[:80]}")

# Items WITH candidates - analyze scores by unit
with_cand = [m for m in matches if len(m.get("candidates", [])) > 0]
print(f"\n=== С КАНДИДАТАМИ: {len(with_cand)} ===")

# Score by unit type
unit_score_map = {}
for m in with_cand:
    code = m.get("ksr_code", "")
    ksr = ksr_by_code.get(code)
    if ksr is None:
        continue
    u = ksr.get("unit", "") or "—"
    s = m.get("score") or 0
    if u not in unit_score_map:
        unit_score_map[u] = []
    unit_score_map[u].append(s)

print("\nСРЕДНИЙ СКОР ПО ЕДИНИЦАМ ИЗМЕРЕНИЯ (ТОП-15):")
unit_avg = [(u, sum(vals)/len(vals), len(vals)) for u, vals in unit_score_map.items()]
unit_avg.sort(key=lambda x: x[2], reverse=True)
for unit, avg, cnt in unit_avg[:15]:
    print(f"  [{cnt:5d}] {unit:8s} -> средний скор: {avg:.3f}")

# Check: do high-score items share specific characteristics?
high_score = [m for m in with_cand if (m.get("score") or 0) >= 0.6]
print(f"\n=== ВЫСОКИЙ СКОР (>=0.6): {len(high_score)} ===")
for m in high_score[:10]:
    code = m.get("ksr_code", "")
    ksr = ksr_by_code.get(code)
    name = ksr["name_raw"][:60] if ksr else "?"
    print(f"  score={m['score']} conf={m['confidence']} [{ksr.get('unit','?') if ksr else '?'}] {name}")

# Analyze purchase row counts
print(f"\n=== ИНФОРМАЦИЯ О ЗАКУПКАХ ===")
print(f"Всего записей закупок: {len(purchases)}")
purchase_units = Counter(p.get("unit", "") or "—" for p in purchases)
print("ТОП-10 единиц закупок:")
for u, cnt in purchase_units.most_common(10):
    print(f"  [{cnt:5d}] {u}")

# Show matches that are above 0.8 (high confidence)
print(f"\n=== HIGH CONFIDENCE (3 шт) ===")
for m in matches:
    if m.get("confidence") == "high":
        code = m.get("ksr_code", "")
        ksr = ksr_by_code.get(code)
        name = ksr["name_raw"][:80] if ksr else "?"
        reasons = m.get("reasons_json", "[]")
        print(f"  score={m['score']} [{ksr.get('unit','?') if ksr else '?'}] {name}")
        print(f"  reasons: {reasons}")
        print()
