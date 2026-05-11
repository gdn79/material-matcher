"""Analyze why общестрой no-candidate items have no category."""
import json, sys
from pathlib import Path
from collections import Counter

sys.path.insert(0, r"D:\CODEX\Build")

from material_matcher.extractors import _detect_category
# from material_matcher.normalization import normalize_name

DATA = Path(r"D:\CODEX\Build\data\app_state\workspaces\123333-fe4c1cd6")
matches = json.loads((DATA / "matches.json").read_text(encoding="utf-8"))
ksr_items = json.loads((DATA / "ksr_items.json").read_text(encoding="utf-8"))
ksr_by_code = {item["ksr_code"]: item for item in ksr_items}

no_cand_obs = [
    m for m in matches
    if len(m.get("candidates", [])) == 0 and m.get("ksr_class") == "общестрой"
]

print(f"Общестрой без кандидатов: {len(no_cand_obs)}")

# Test category detection on these items
new_cat_missed = 0
cat_failures = Counter()
examples = []

for m in no_cand_obs:
    ksr = ksr_by_code.get(m.get("ksr_code", ""))
    if ksr is None:
        continue
    name = ksr.get("name_raw") or ksr.get("name") or ""
    if not name:
        continue
    
    # What does _detect_category return?
    cat = _detect_category(name)
    if cat is None:
        cat_failures["None"] += 1
        if len(examples) < 30:
            tokens = name.lower().split()
            examples.append((name[:80], tokens[:8]))
    else:
        new_cat_missed += 1
        if len(examples) < 30:
            examples.append((f"[{cat}] {name[:70]}", []))

print(f"\nИз них _detect_category возвращает None: {cat_failures['None']}")
print(f"_detect_category вернул категорию: {new_cat_missed}")
print(f"\n--- ПРИМЕРЫ (первые 30) ---")
for name, tokens in examples:
    if tokens:
        print(f"  TOKENS: {' '.join(tokens)}")
    print(f"  {name[:100]}")

# What tokens appear in these names?
all_tokens = Counter()
for m in no_cand_obs:
    ksr = ksr_by_code.get(m.get("ksr_code", ""))
    if ksr is None:
        continue
    name = ksr.get("name_raw") or ksr.get("name") or ""
    for token in name.lower().split():
        # strip punctuation
        token = token.strip(".,;:!?()[]\"'-")
        if token and len(token) > 1:
            all_tokens[token] += 1

print(f"\n--- ТОП-50 ТОКЕНОВ В ИМЕНАХ БЕЗКАНДИДАТНЫХ ---")
for token, cnt in all_tokens.most_common(50):
    print(f"  [{cnt:5d}] {token}")
