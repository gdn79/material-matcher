"""Re-run matching with updated categories, save stats."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, r"D:\CODEX\Build")
from material_matcher.service import MatchingService

DATA = Path(r"D:\CODEX\Build\data\app_state\workspaces\123333-fe4c1cd6")

# 1. Save current matches as "before"
before_path = DATA / "matches_before.json"
if not before_path.exists():
    current = json.loads((DATA / "matches.json").read_text(encoding="utf-8"))
    before_path.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved old matches ({len(current)} items) to matches_before.json")
else:
    print("matches_before.json already exists")

# 2. Run matching with updated code
print("\nRunning matching with updated categories...")
t0 = time.time()
svc = MatchingService.for_workspace("123333-fe4c1cd6")
result = svc.run_matching_sync(top_n=5)
elapsed = time.time() - t0
print(f"Done in {elapsed:.1f}s. Result: {result}")

# 3. Analyze new matches
new = json.loads((DATA / "matches.json").read_text(encoding="utf-8"))
print(f"\nNew matches: {len(new)}")

# Quick stats
no_cand = sum(1 for m in new if len(m.get("candidates", [])) == 0)
with_cand = len(new) - no_cand
scores = [m["score"] for m in new if m.get("score") is not None]
avg_score = sum(scores)/len(scores) if scores else 0

# Statuses
from collections import Counter
statuses = Counter(m["status"] for m in new)
spec_count = statuses.get("специфика", 0)
review_count = statuses.get("review", 0)

# Confidence
confs = Counter(m.get("confidence") for m in new)

# KSR class breakdown for no-candidates
nc_by_class = Counter(m.get("ksr_class", "unknown") for m in new if len(m.get("candidates", [])) == 0)

print(f"  With candidates: {with_cand} ({with_cand/len(new)*100:.1f}%)")
print(f"  No candidates: {no_cand} ({no_cand/len(new)*100:.1f}%)")
print(f"  Avg score: {avg_score:.3f}")
print(f"  Status: review={review_count}, специфика={spec_count}")
print(f"  Confidence: high={confs.get('high',0)}, medium={confs.get('medium',0)}, low={confs.get('low',0)}, None={confs.get(None,0)}")
print(f"  No-candidate by class: {dict(nc_by_class.most_common())}")

# Score buckets
print("\nScore distribution:")
for lo, hi in [(0,0.2),(0.2,0.3),(0.3,0.4),(0.4,0.5),(0.5,0.6),(0.6,0.8),(0.8,1.0)]:
    cnt = sum(1 for s in scores if lo <= s < hi)
    print(f"  [{lo}-{hi}): {cnt:5d} ({cnt/len(scores)*100:.1f}%)")

# Save new stats
new_stats = {
    "total": len(new),
    "with_candidates": with_cand,
    "no_candidates": no_cand,
    "avg_score": round(avg_score, 3),
    "statuses": dict(statuses),
    "confidence": {str(k): v for k, v in confs.items()},
    "no_candidate_by_class": {k: v for k, v in nc_by_class.most_common()},
}
Path(r"D:\CODEX\Build\data\matches_stats_after.json").write_text(
    json.dumps(new_stats, ensure_ascii=False, indent=2), encoding="utf-8")
print("\nSaved matches_stats_after.json")
