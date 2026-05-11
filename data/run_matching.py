"""Run matching with updated code and generate before/after comparison."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from material_matcher.service import MatchingService

DATA = Path(__file__).parent / "app_state/workspaces/123333-fe4c1cd6"

# Save current matches as "before"
before = json.loads((DATA / "matches.json").read_text(encoding="utf-8"))
(DATA / "matches_before.json").write_text(json.dumps(before, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"Before: {len(before)} matches saved to matches_before.json")

# Run matching with updated code
svc = MatchingService.for_workspace("123333-fe4c1cd6")
result = svc.run_matching_sync(top_n=5)
print(f"Match result: {result}")

# Load new matches
after = json.loads((DATA / "matches.json").read_text(encoding="utf-8"))
print(f"After: {len(after)} matches")
