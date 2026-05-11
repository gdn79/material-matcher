import json
from pathlib import Path
from collections import Counter

path = Path(r"D:\CODEX\Build\data\app_state\workspaces\123333-fe4c1cd6\matches.json")
matches = json.loads(path.read_text(encoding="utf-8"))
total = len(matches)

lines = []
lines.append("=== ОБЩАЯ СТАТИСТИКА ===")
lines.append(f"Всего записей: {total}")

statuses = Counter(m["status"] for m in matches)
lines.append("")
lines.append("=== СТАТУСЫ ===")
for k, v in statuses.most_common():
    lines.append(f"  {k}: {v} ({v/total*100:.1f}%)")

scores = [m["score"] for m in matches if m.get("score") is not None]
lines.append("")
lines.append(f"=== SCORE (n={len(scores)}) ===")
lines.append(f"  Средний: {sum(scores)/len(scores):.3f}")
lines.append(f"  Мин: {min(scores):.3f}, Макс: {max(scores):.3f}")

buckets = [(0.0, 0.2), (0.2, 0.3), (0.3, 0.4), (0.4, 0.5), (0.5, 0.6),
           (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.0), (1.0, 1.01)]
lines.append("")
lines.append("=== РАСПРЕДЕЛЕНИЕ SCORE ===")
for lo, hi in buckets:
    cnt = sum(1 for s in scores if lo <= s < hi)
    bar = "#" * int(cnt / max(len(scores), 1) * 200)
    lines.append(f"  [{lo:.1f}-{hi:.1f}): {cnt:5d} ({cnt/len(scores)*100:5.1f}%) {bar}")

conf = Counter(m.get("confidence") for m in matches)
lines.append("")
lines.append("=== CONFIDENCE ===")
for k, v in conf.most_common():
    lines.append(f"  {k}: {v} ({v/total*100:.1f}%)")

with_candidates = sum(1 for m in matches if len(m.get("candidates", [])) > 0)
no_candidates = total - with_candidates
lines.append("")
lines.append("=== КАНДИДАТЫ ===")
lines.append(f"  С кандидатами: {with_candidates} ({with_candidates/total*100:.1f}%)")
lines.append(f"  Без кандидатов: {no_candidates} ({no_candidates/total*100:.1f}%)")
cand_counts = [len(m.get("candidates", [])) for m in matches if m.get("candidates")]
lines.append(f"  Среднее кандидатов: {sum(cand_counts)/len(cand_counts):.1f}")
lines.append(f"  Всего кандидатов (сумма): {sum(cand_counts)}")

with_selected = sum(1 for m in matches if len(m.get("selected_purchase_ids", [])) > 0)
lines.append("")
lines.append("=== ВЫБРАННЫЕ ===")
lines.append(f"  С выбранными purchase: {with_selected}")

all_reasons = []
for m in matches:
    reasons = m.get("reasons_json", "[]")
    try:
        all_reasons.extend(json.loads(reasons))
    except Exception:
        pass
reason_counts = Counter(all_reasons)
lines.append("")
lines.append("=== ТОП-20 ПРИЧИН ===")
for reason, cnt in reason_counts.most_common(20):
    lines.append(f"  [{cnt:5d}] {reason}")

no_cand_items = [m for m in matches if len(m.get("candidates", [])) == 0]
lines.append("")
lines.append(f"=== ПРИМЕРЫ БЕЗ КАНДИДАТОВ ({min(10, len(no_cand_items))} шт) ===")
for item in no_cand_items[:10]:
    ksr = item.get("ksr_code", "?")
    sc = item.get("score")
    cf = item.get("confidence")
    lines.append(f"  KSR: {ksr} | score={sc} | conf={cf}")
if len(no_cand_items) > 10:
    lines.append(f"  ... и ещё {len(no_cand_items) - 10} записей без кандидатов")

# Purchase rows stats
selected_ids = set()
for m in matches:
    for pid in m.get("selected_purchase_ids", []):
        selected_ids.add(pid)
lines.append("")
lines.append("=== УНИКАЛЬНЫЕ ЗАКУПКИ ===")
lines.append(f"  Уникальных purchase_id в selected: {len(selected_ids)}")

# Top KSR codes with most candidates
by_candidate_count = sorted(matches, key=lambda m: len(m.get("candidates", [])), reverse=True)
lines.append("")
lines.append("=== ТОП-10 ПО ЧИСЛУ КАНДИДАТОВ ===")
for item in by_candidate_count[:10]:
    ksr = item.get("ksr_code", "?")
    nc = len(item.get("candidates", []))
    sc = item.get("score")
    lines.append(f"  KSR: {ksr} | кандидатов: {nc} | score={sc}")

out_path = Path(r"D:\CODEX\Build\data\matches_analysis.txt")
out_path.write_text("\n".join(lines), encoding="utf-8")
print(f"OK: {out_path}")
