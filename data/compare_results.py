"""Comprehensive comparison: before (initial old code) vs after (all improvements + new categories)."""
import json, sys
from pathlib import Path
from collections import Counter

sys.path.insert(0, r"D:\CODEX\Build")
from material_matcher.extractors import _detect_category

DATA = Path(r"D:\CODEX\Build\data\app_state\workspaces\123333-fe4c1cd6")

# Load current matches (AFTER all improvements + new categories)
matches = json.loads((DATA / "matches.json").read_text(encoding="utf-8"))
ksr_items = json.loads((DATA / "ksr_items.json").read_text(encoding="utf-8"))
purchase_rows = json.loads((DATA / "purchase_rows.json").read_text(encoding="utf-8"))
ksr_by_code = {item["ksr_code"]: item for item in ksr_items}

# ============== CURRENT (AFTER) ANALYSIS ==============
total = len(matches)
scores = [m["score"] for m in matches if m.get("score") is not None]
no_cand = [m for m in matches if len(m.get("candidates", [])) == 0]
with_cand = total - len(no_cand)

statuses = Counter(m["status"] for m in matches)
confs = Counter(m.get("confidence") for m in matches)
classes = Counter(m.get("ksr_class", "unknown") for m in matches)

# ============== COMPARISON TABLE ==============
# OLD RESULTS (before ANY improvements - from matches_analysis.txt)
old = {
    "total": 81301,
    "with_candidates": 48833,
    "no_candidates": 32468,
    "no_cand_pct": 39.9,
    "avg_score": 0.281,
    "high_conf": 6,
    "medium_conf": 636,
    "low_conf": 48191,
    "unique_purchases": 3463,
    "scores_0_0_2": 12569,
    "scores_0_2_0_3": 17281,
    "scores_0_3_0_4": 13918,
    "scores_0_4_0_5": 3680,
    "scores_0_5_0_6": 1031,
    "scores_ge_0_6": 355,  # 340+8+5+1+1 (from analysis text)
    "total_scores": 48833,
}

# INTERMEDIATE RESULTS (after classifier + expanded categories but before new bitumen/mastic/etc.)
prev = {
    "total": 81301,
    "with_candidates": 70112,
    "no_candidates": 11189,
    "no_cand_pct": 13.76,
    "avg_score": 0.343,
    "high_conf": 11,
    "medium_conf": 1985,
    "low_conf": 68116,
    "unique_purchases": 3364,
    "scores_0_0_2": 6725,
    "scores_0_2_0_3": 10091,
    "scores_0_3_0_4": 40076,
    "scores_0_4_0_5": 9496,
    "scores_0_5_0_6": 2612,
    "scores_ge_0_6": 1112,
    "total_scores": 70112,
}

# CURRENT results
now_data = {
    "total": total,
    "with_candidates": with_cand,
    "no_candidates": total - with_cand,
    "no_cand_pct": (total - with_cand) / total * 100,
    "avg_score": sum(scores) / len(scores) if scores else 0,
    "high_conf": confs.get("high", 0),
    "medium_conf": confs.get("medium", 0),
    "low_conf": confs.get("low", 0),
    "unique_purchases": len(set(pid for m in matches for pid in m.get("selected_purchase_ids", []))),
    "scores_0_0_2": sum(1 for s in scores if 0 <= s < 0.2),
    "scores_0_2_0_3": sum(1 for s in scores if 0.2 <= s < 0.3),
    "scores_0_3_0_4": sum(1 for s in scores if 0.3 <= s < 0.4),
    "scores_0_4_0_5": sum(1 for s in scores if 0.4 <= s < 0.5),
    "scores_0_5_0_6": sum(1 for s in scores if 0.5 <= s < 0.6),
    "scores_ge_0_6": sum(1 for s in scores if s >= 0.6),
    "total_scores": len(scores),
}

# Print comparison
stages = [
    ("Без улучшений (старый код)", old),
    ("После классификатора + категорий", prev),
    ("+ новые категории (битум, мастика и т.д.)", now_data),
]

print("СРАВНИТЕЛЬНЫЙ АНАЛИЗ matches.json")
print("=" * 120)
print(f"{'Показатель':35s} {'Без улучшений':>20s} {'+класс+кат':>20s} {'+нов.категории':>20s}")
print("-" * 120)

metrics = [
    ("Всего записей", "total", "d"),
    ("С кандидатами", "with_candidates", "d"),
    ("Без кандидатов", "no_candidates", "d"),
    ("Без кандидатов (%)", "no_cand_pct", ".1f%"),
    ("Средний score", "avg_score", ".3f"),
    ("High confidence", "high_conf", "d"),
    ("Medium confidence", "medium_conf", "d"),
    ("Уникальных закупок", "unique_purchases", "d"),
]

for name, key, fmt in metrics:
    vals = []
    for stage in stages:
        v = stage[1][key]
        if fmt == "d":
            vals.append(f"{v:>20}")
        elif fmt == ".3f":
            vals.append(f"{v:>20.3f}")
        elif fmt == ".1f%":
            vals.append(f"{v:>19.1f}%")
    print(f"{name:35s} {' '.join(vals)}")

print()
print("РАСПРЕДЕЛЕНИЕ SCORE")
print(f"{'Диапазон':15s} {'Без улучшений':>20s} {'+класс+кат':>20s} {'+нов.категории':>20s}")
print("-" * 75)

buckets = [
    ("0.0-0.2", "scores_0_0_2"),
    ("0.2-0.3", "scores_0_2_0_3"),
    ("0.3-0.4", "scores_0_3_0_4"),
    ("0.4-0.5", "scores_0_4_0_5"),
    ("0.5-0.6", "scores_0_5_0_6"),
    (">=0.6", "scores_ge_0_6"),
]
for label, key in buckets:
    vals = []
    for stage in stages:
        v = stage[1][key]
        total_s = stage[1]["total_scores"]
        pct = v / total_s * 100
        vals.append(f"{v:5d} ({pct:5.1f}%)")
    print(f"{label:15s} {vals[0]:>20s} {vals[1]:>20s} {vals[2]:>20s}")

# No-candidate breakdown
print()
nc_obs_now = sum(1 for m in no_cand if m.get("ksr_class") == "общестрой")
nc_spec_now = sum(1 for m in no_cand if m.get("ksr_class") == "специфика")
print(f"Без кандидатов сейчас: {len(no_cand)} (из них общестрой: {nc_obs_now}, специфика: {nc_spec_now})")
print(f"Снижение с момента 'после классификатора': {11189 - len(no_cand)} ({(11189 - len(no_cand))/11189*100:.1f}%)")
print(f"Снижение с момента 'без улучшений': {32468 - len(no_cand)} ({(32468 - len(no_cand))/32468*100:.1f}%)")

# What categories do remaining no-candidate общестрой items have?
print()
print("КАТЕГОРИИ ОСТАВШИХСЯ БЕЗКАНДИДАТНЫХ ОБЩЕСТРОЙ")
nc_obs_ksr = [ksr_by_code.get(m.get("ksr_code", "")) for m in no_cand if m.get("ksr_class") == "общестрой"]
nc_obs_ksr = [k for k in nc_obs_ksr if k is not None]
cat_counts = Counter()
for k in nc_obs_ksr:
    cat = k.get("category") or "—"
    cat_counts[cat] += 1
for cat, cnt in cat_counts.most_common(20):
    print(f"  [{cnt:5d}] {cat}")

# Now check: how many of the 1391 newly-matched items gained categories?
print()
print("НОВЫЕ КАТЕГОРИИ ДЛЯ РАНЕЕ БЕЗКАНДИДАТНЫХ")
# We can detect which items were newly matched by looking for items that 
# now have candidates but previously didn't (in prev stage we had 11189 no-cand)
# Since we can't access the old matches directly, let's check which categories
# are being assigned by _detect_category to the no-candidate items that were fixed

# Let's use the BEFORE version (loaded from matches_before.json)
before = json.loads((DATA / "matches_before.json").read_text(encoding="utf-8"))
before_no_cand_codes = set()
for m in before:
    if len(m.get("candidates", [])) == 0:
        before_no_cand_codes.add(m["ksr_code"])

print(f"Было без кандидатов (в before): {len(before_no_cand_codes)}")

newly_matched = 0
newly_categories = Counter()
newly_scores = []
still_no_cand = 0
for m in matches:
    if m["ksr_code"] in before_no_cand_codes:
        if len(m.get("candidates", [])) > 0:
            newly_matched += 1
            newly_scores.append(m["score"])
            ksr = ksr_by_code.get(m["ksr_code"])
            if ksr:
                newly_categories[ksr.get("category") or "—"] += 1
        else:
            still_no_cand += 1

print(f"Из них сейчас с кандидатами: {newly_matched}")
print(f"Всё ещё без кандидатов: {still_no_cand}")
if newly_scores:
    print(f"Средний score новых совпадений: {sum(newly_scores)/len(newly_scores):.3f}")

print()
print("ТОП-15 НОВЫХ КАТЕГОРИЙ:")
for cat, cnt in newly_categories.most_common(15):
    print(f"  [{cnt:5d}] {cat}")

# Also: how many purchase rows now have categories?
print()
purchase_cats = Counter()
for pr in purchase_rows:
    material = MaterialRecord(source_id=pr["source_id"], raw_name=pr["raw_name"], unit=pr["unit"])
    enriched = enrich_record(material)
    purchase_cats[enriched.category or "—"] += 1
print("КАТЕГОРИИ ЗАКУПОК (после enrich_record с новыми keywords):")
for cat, cnt in purchase_cats.most_common(20):
    print(f"  [{cnt:5d}] {cat}")
