import json, sys
from pathlib import Path
from collections import Counter

DATA = Path(r"D:\CODEX\Build\data\app_state\workspaces\123333-fe4c1cd6")
matches = json.loads((DATA / "matches.json").read_text(encoding="utf-8"))
ksr_items = json.loads((DATA / "ksr_items.json").read_text(encoding="utf-8"))
purchases = json.loads((DATA / "purchase_rows.json").read_text(encoding="utf-8"))
ksr_by_code = {item["ksr_code"]: item for item in ksr_items}

print("=" * 70)
print("АНАЛИЗ matches.json (НОВЫЙ, С УЛУЧШЕНИЯМИ)")
print("=" * 70)
print(f"Всего записей: {len(matches)}")
print(f"KSR items: {len(ksr_items)}")
print(f"Purchase rows: {len(purchases)}")
print()

# Status breakdown
statuses = Counter(m["status"] for m in matches)
print("--- СТАТУСЫ ---")
for s, cnt in statuses.most_common():
    print(f"  {s}: {cnt} ({cnt/len(matches)*100:.1f}%)")

# KSR class breakdown
ksr_class_counts = Counter(m.get("ksr_class", "unknown") for m in matches)
print()
print("--- KSR CLASS ---")
for cls, cnt in ksr_class_counts.most_common():
    print(f"  {cls}: {cnt} ({cnt/len(matches)*100:.1f}%)")

# No-candidate analysis by class
print()
print("--- БЕЗ КАНДИДАТОВ ПО КЛАССАМ ---")
no_cand = [m for m in matches if len(m.get("candidates", [])) == 0]
print(f"  Всего без кандидатов: {len(no_cand)} ({len(no_cand)/len(matches)*100:.1f}%)")
nc_by_class = Counter(m.get("ksr_class", "unknown") for m in no_cand)
for cls, cnt in nc_by_class.most_common():
    print(f"  {cls}: {cnt} ({cnt/len(no_cand)*100:.1f}% от безкандидатных)")
    
# Same analysis by class and category
print()
print("--- ТОП-10 КАТЕГОРИЙ СРЕДИ БЕЗКАНДИДАТНЫХ ОБЩЕСТРОЙ ---")
no_cand_obs = [m for m in no_cand if m.get("ksr_class") == "общестрой"]
no_cand_obs_ksr = [ksr_by_code.get(m.get("ksr_code", "")) for m in no_cand_obs]
no_cand_obs_ksr = [k for k in no_cand_obs_ksr if k is not None]
cat_counts = Counter()
for k in no_cand_obs_ksr:
    cat = k.get("category") or "—"
    cat_counts[cat] += 1
for cat, cnt in cat_counts.most_common(10):
    print(f"  [{cnt:5d}] {cat}")

# Score stats
scores = [m["score"] for m in matches if m.get("score") is not None]
print()
print(f"--- SCORE (n={len(scores)}) ---")
print(f"  Средний: {sum(scores)/len(scores):.3f}")
print(f"  Мин: {min(scores):.3f}, Макс: {max(scores):.3f}")

# Score buckets
buckets = [(0.0, 0.2), (0.2, 0.3), (0.3, 0.4), (0.4, 0.5), (0.5, 0.6),
           (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.0), (1.0, 1.01)]
print()
print("--- РАСПРЕДЕЛЕНИЕ SCORE ---")
for lo, hi in buckets:
    cnt = sum(1 for s in scores if lo <= s < hi)
    bar = "#" * int(cnt / max(len(scores), 1) * 200)
    print(f"  [{lo:.1f}-{hi:.1f}): {cnt:5d} ({cnt/len(scores)*100:5.1f}%) {bar}")

# Confidence
confidence_counts = Counter(m.get("confidence") for m in matches)
print()
print("--- CONFIDENCE ---")
for k, v in confidence_counts.most_common():
    label = k if k is not None else "None"
    print(f"  {label}: {v} ({v/len(matches)*100:.1f}%)")

# Candidates
with_cand = sum(1 for m in matches if len(m.get("candidates", [])) > 0)
print()
print("--- КАНДИДАТЫ ---")
print(f"  С кандидатами: {with_cand} ({with_cand/len(matches)*100:.1f}%)")
print(f"  Без кандидатов: {len(no_cand)} ({len(no_cand)/len(matches)*100:.1f}%)")

cand_counts_list = [len(m.get("candidates", [])) for m in matches if m.get("candidates")]
print(f"  Среднее кандидатов: {sum(cand_counts_list)/len(cand_counts_list):.1f}")
print(f"  Всего кандидатов (сумма): {sum(cand_counts_list)}")

# Selected
with_selected = sum(1 for m in matches if len(m.get("selected_purchase_ids", [])) > 0)
print()
print("--- ВЫБРАННЫЕ ---")
print(f"  С выбранными purchase: {with_selected}")

# Unique purchases
selected_ids = set()
for m in matches:
    for pid in m.get("selected_purchase_ids", []):
        selected_ids.add(pid)
print(f"  Уникальных purchase_id в selected: {len(selected_ids)}")

# Reasons
all_reasons = []
for m in matches:
    reasons = m.get("reasons_json", "[]")
    try:
        all_reasons.extend(json.loads(reasons))
    except Exception:
        pass
reason_counts = Counter(all_reasons)
print()
print("--- ТОП-20 ПРИЧИН ---")
for reason, cnt in reason_counts.most_common(20):
    print(f"  [{cnt:5d}] {reason}")

# ============ COMPARISON WITH OLD RESULTS ============
print()
print("=" * 70)
print("СРАВНЕНИЕ С ПРЕДЫДУЩИМИ РЕЗУЛЬТАТАМИ")
print("=" * 70)
print()

# Old results (from matches_analysis.txt - generated with code BEFORE improvements)
old_no_cand_pct = 39.9
new_no_cand_pct = len(no_cand)/len(matches)*100
delta_no = old_no_cand_pct - new_no_cand_pct

old_avg = 0.281
new_avg = sum(scores)/len(scores)

old_unique_purchases = 3463
new_unique_purchases = len(selected_ids)

old_high = 6
new_high = confidence_counts.get("high", 0)
old_med = 636
new_med = confidence_counts.get("medium", 0)

headers = ["Показатель", "Было", "Стало", "Изменение"]
rows = [
    ("Без кандидатов (%)", f"{old_no_cand_pct:.1f}%", f"{new_no_cand_pct:.1f}%", f"{delta_no:+.1f}%"),
    ("Средний score", f"{old_avg:.3f}", f"{new_avg:.3f}", f"{new_avg-old_avg:+.3f}"),
    ("High confidence (шт)", f"{old_high}", f"{new_high}", f"{new_high-old_high:+d}"),
    ("Medium confidence (шт)", f"{old_med}", f"{new_med}", f"{new_med-old_med:+d}"),
    ("Уникальных закупок", f"{old_unique_purchases}", f"{new_unique_purchases}", f"{new_unique_purchases-old_unique_purchases:+d}"),
]
col_widths = [max(len(str(r[i])) for r in rows + [headers]) for i in range(4)]
fmt = "  ".join(f"{{:<{w}}}" for w in col_widths)
print(fmt.format(*headers))
print("-" * sum(col_widths) + "---")
for row in rows:
    print(fmt.format(*row))

print()
print("--- РАСПРЕДЕЛЕНИЕ SCORE (сравнение) ---")
# Old distribution (matches_analysis.txt was from OLD code without improvements)
old_total_scores = 48833  # from analysis
old_dist = {"0.0-0.2": 12569, "0.2-0.3": 17281, "0.3-0.4": 13918, "0.4-0.5": 3680, "0.5-0.6": 1031, "0.6-0.7": 340, "0.7-0.8": 8, "0.8-0.9": 5, "1.0": 1}
new_total_scores = len(scores)

for lo, hi in buckets:
    cnt = sum(1 for s in scores if lo <= s < hi)
    label = "1.0" if hi >= 1.0 else f"{lo}-{hi}"
    old_cnt = old_dist.get(label, 0)
    old_pct = old_cnt / old_total_scores * 100
    new_pct = cnt / new_total_scores * 100
    delta_pct = new_pct - old_pct
    print(f"  {label:12s}: old={old_cnt:5d} ({old_pct:5.1f}%)  new={cnt:5d} ({new_pct:5.1f}%)  delta={delta_pct:+6.1f}%")

# Now let's also analyze the 11,189 no-candidate общестрой items
print()
print("=" * 70)
print("ДЕТАЛЬНЫЙ АНАЛИЗ БЕЗКАНДИДАТНЫХ ОБЩЕСТРОЙ")
print("=" * 70)
print(f"  Всего без кандидатов: {len(no_cand)}")
print(f"  Из них общестрой: {len(no_cand_obs)}")

# What categories are these no-cand общестрой items?
print()
print("--- ТОП-20 КАТЕГОРИЙ БЕЗКАНДИДАТНЫХ ОБЩЕСТРОЙ ---")
for cat, cnt in cat_counts.most_common(20):
    print(f"  [{cnt:5d}] {cat}")

# Sample 15 no-cand общестрой items with names
print()
print("--- ПРИМЕРЫ (15 случ.) БЕЗКАНДИДАТНЫХ ОБЩЕСТРОЙ ---")
import random
random.seed(42)
sample = random.sample(no_cand_obs_ksr, min(15, len(no_cand_obs_ksr)))
for k in sample:
    cat = k.get("category") or "—"
    unit = k.get("unit") or "—"
    name = (k.get("name_raw") or k.get("name") or "?")[:70]
    print(f"  [{cat:12s}] [{unit:8s}] {name}")
