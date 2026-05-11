"""Incremental matching: only re-run no-candidate общестрой items."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, r"D:\CODEX\Build")
from material_matcher.matcher import MaterialMatcher
from material_matcher.extractors import enrich_record
from material_matcher.models import MaterialRecord
from material_matcher.normalization import normalize_text

DATA = Path(r"D:\CODEX\Build\data\app_state\workspaces\123333-fe4c1cd6")

# Load data
matches = json.loads((DATA / "matches.json").read_text(encoding="utf-8"))
ksr_rows = json.loads((DATA / "ksr_items.json").read_text(encoding="utf-8"))
purchase_rows = json.loads((DATA / "purchase_rows.json").read_text(encoding="utf-8"))

print(f"KSR items: {len(ksr_rows)}")
print(f"Purchase rows: {len(purchase_rows)}")
print(f"Matches: {len(matches)}")

# Index KSR by code
ksr_by_code = {}
for k in ksr_rows:
    ksr_by_code[k["ksr_code"]] = k

# Build matcher using purchase rows (with updated categories via enrich_record)
purchase_material_records = [
    MaterialRecord(source_id=row["source_id"], raw_name=row["raw_name"], unit=row["unit"])
    for row in purchase_rows
]
matcher = MaterialMatcher(purchase_material_records)
print(f"Matcher initialized with {len(purchase_rows)} purchases")

# Find no-candidate общестрой items
target_indices = []
for i, m in enumerate(matches):
    cand = m.get("candidates", [])
    if len(cand) == 0 and m.get("ksr_class") == "общестрой":
        target_indices.append(i)

print(f"Targets to re-match: {len(target_indices)}")

# Process in batches
BATCH_SIZE = 1000
top_n = 5
purchase_index = {row["id"]: row for row in purchase_rows}

t0 = time.time()

for batch_start in range(0, len(target_indices), BATCH_SIZE):
    batch = target_indices[batch_start:batch_start + BATCH_SIZE]
    
    for idx in batch:
        m = matches[idx]
        ksr_code = m["ksr_code"]
        ksr_row = ksr_by_code.get(ksr_code)
        if ksr_row is None:
            continue
        
        ksr_material = MaterialRecord(
            source_id=ksr_row["ksr_code"],
            raw_name=ksr_row["name_raw"],
            unit=ksr_row["unit"],
        )
        
        result = matcher.match(ksr_material, top_n=top_n)
        
        # Convert candidates to the match format
        candidate_entries = []
        for rank, candidate in enumerate(result.candidates, start=1):
            purchase_row = None
            for pr in purchase_rows:
                if pr["source_id"] == candidate.purchase.source_id:
                    purchase_row = pr
                    break
            if purchase_row is None:
                continue
            candidate_entries.append({
                "purchase_row_id": int(purchase_row["id"]),
                "score": candidate.score,
                "confidence": candidate.confidence,
                "reasons_json": json.dumps(list(candidate.reasons), ensure_ascii=False),
                "rank_index": rank,
            })
        
        # Update match
        m["candidates"] = candidate_entries
        
        # Update selected_purchase_ids, score, confidence
        if candidate_entries:
            top_candidate = result.candidates[0]
            m["score"] = top_candidate.score
            m["confidence"] = top_candidate.confidence
            m["reasons_json"] = json.dumps(list(top_candidate.reasons), ensure_ascii=False)
            m["selected_purchase_ids"] = [candidate_entries[0]["purchase_row_id"]]
            m["status"] = "review"
        else:
            m["score"] = None
            m["confidence"] = None
            m["selected_purchase_ids"] = []
            m["reasons_json"] = "[]"
    
    elapsed = time.time() - t0
    done = batch_start + len(batch)
    rate = done / elapsed if elapsed > 0 else 0
    remaining = len(target_indices) - done
    eta = remaining / rate if rate > 0 else 0
    print(f"  Processed {done}/{len(target_indices)} ({rate:.1f}/s, ETA {eta:.0f}s)")
    
    # Save incrementally
    if batch_start % (BATCH_SIZE * 5) == 0 or done >= len(target_indices):
        (DATA / "matches.json").write_text(
            json.dumps(matches, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  Saved checkpoint")

# Final save
(DATA / "matches.json").write_text(
    json.dumps(matches, ensure_ascii=False, indent=2), encoding="utf-8")

elapsed = time.time() - t0
print(f"\nDone in {elapsed:.1f}s ({elapsed/60:.1f} min)")

# Summary
no_cand_now = sum(1 for m in matches if len(m.get("candidates", [])) == 0)
no_cand_obs = sum(1 for m in matches if len(m.get("candidates", [])) == 0 and m.get("ksr_class") == "общестрой")
print(f"Overall: {len(matches)} items, {no_cand_now} no-candidates, {no_cand_obs} общестрой no-candidates")
