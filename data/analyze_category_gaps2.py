"""Debug: show actual purchase names for some keywords."""
import json
from pathlib import Path

p = Path(r"D:\CODEX\Build\data\app_state\workspaces\123333-fe4c1cd6\purchase_rows.json")
purchases = json.loads(p.read_text(encoding="utf-8"))

for kw in ["битум", "кабель"]:
    matches = [p_rec for p_rec in purchases if kw in (p_rec.get("raw_name") or "").lower()]
    print(f"\n=== \"{kw}\" in purchase: {len(matches)} ===")
    for i, p_rec in enumerate(matches[:5]):
        raw = p_rec.get("raw_name", "")
        norm = p_rec.get("normalized_name", "")
        unit = p_rec.get("unit", "")
        print(f"  [{i}] raw=[{raw[:80]}] unit={unit} cat from norm=[{norm[:80]}]")
    if len(matches) > 5:
        print(f"  ... and {len(matches)-5} more")

# Also check what categories these purchases have - do they have any?
print("\n=== Purchase categories ===")
from collections import Counter
cats = Counter()
for p_rec in purchases:
    # There is no category field in raw JSON - enrich_record adds it
    pass

# Let's check how many KSR общестрой no-candidate items have names containing
# keywords that DO exist in purchases
ksr_path = Path(r"D:\CODEX\Build\data\app_state\workspaces\123333-fe4c1cd6\ksr_items.json")
ksr_items = json.loads(ksr_path.read_text(encoding="utf-8"))

match_path = Path(r"D:\CODEX\Build\data\app_state\workspaces\123333-fe4c1cd6\matches.json")
matches = json.loads(match_path.read_text(encoding="utf-8"))
no_cand_obs = [
    m for m in matches
    if len(m.get("candidates", [])) == 0 and m.get("ksr_class") == "общестрой"
]
ksr_by_code = {k["ksr_code"]: k for k in ksr_items}

print(f"\n=== No-cand общестрой items matching purchase keywords ===")
purchase_all_names = set()
for p_rec in purchases:
    raw = (p_rec.get("raw_name") or "").lower()
    for word in raw.split():
        purchase_all_names.add(word)

# Get all purchase token set for checking
matched_count = 0
sample = []
for m in no_cand_obs[:2000]:
    ksr = ksr_by_code.get(m.get("ksr_code", ""))
    if ksr is None:
        continue
    name = (ksr.get("name_raw") or ksr.get("name") or "").lower()
    tokens = set(name.split())
    common = tokens & purchase_all_names
    # remove pure digits, common words
    common = {t for t in common if not t.isdigit() and len(t) > 2}
    if common:
        matched_count += 1
        if len(sample) < 10:
            sample.append((name[:60], list(common)[:5]))

print(f"Из {len(no_cand_obs)} безкандидатных общестрой:")
print(f"  Имеют общие токены с закупками: {matched_count}")
print(f"  Не имеют: {len(no_cand_obs) - matched_count}")
for name, common in sample:
    print(f"  [{', '.join(common)}] {name}")
