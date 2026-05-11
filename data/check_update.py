"""Check if matches.json was updated by the partial matching run."""
import json
from pathlib import Path

p = Path(r"D:\CODEX\Build\data\app_state\workspaces\123333-fe4c1cd6\matches.json")
d = json.loads(p.read_text(encoding="utf-8"))
total = len(d)
no_cand = sum(1 for m in d if len(m.get("candidates", [])) == 0)
with_cand = total - no_cand
print(f"Total: {total}, With cand: {with_cand}, No cand: {no_cand}")

# Check ksr_class
for m in d[:3]:
    print(f'  ksr_class={m.get("ksr_class")}, status={m["status"]}')

# Check категорий на предмете с битум
ksr = json.loads((p.parent / "ksr_items.json").read_text(encoding="utf-8"))
for k in ksr:
    name = (k.get("name_raw") or "").lower()
    if "битум" in name and "дорожный" in name:
        match = [m for m in d if m["ksr_code"] == k["ksr_code"]]
        if match:
            nc = len(match[0].get("candidates", []))
            sc = match[0].get("score")
            print(f'  [{k["ksr_code"]}] {name[:60]} => cand={nc} score={sc}')
        break

# Also check a паронит item
for k in ksr:
    name = (k.get("name_raw") or "").lower()
    if "паронит" in name:
        match = [m for m in d if m["ksr_code"] == k["ksr_code"]]
        if match:
            nc = len(match[0].get("candidates", []))
            sc = match[0].get("score")
            print(f'  [{k["ksr_code"]}] {name[:60]} => cand={nc} score={sc}')
        break

# Check sizes - were they updated?
import os
stat = p.stat()
print(f"\nFile size: {stat.st_size:,} bytes")
print(f"Modified: {os.path.getmtime(str(p))}")
