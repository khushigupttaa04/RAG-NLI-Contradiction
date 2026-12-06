"""Resolve labelling disagreements into a gold label set, without touching the original files.

Step 1 - list the disagreements:
    python scripts/adjudicate.py list --a data/processed/label_pairs_khushi.csv --b data/processed/label_pairs_priya.csv
    -> data/processed/disagreements_to_resolve.csv   (fill gold_label together)

Step 2 - build the gold file once every disagreement has a gold value:
    python scripts/adjudicate.py merge --a data/processed/label_pairs_khushi.csv --b data/processed/label_pairs_priya.csv
    -> data/processed/label_pairs_gold.csv
"""

import argparse
import csv
import sys
from pathlib import Path

OUT_DIR = Path("data/processed")
TODO = OUT_DIR / "disagreements_to_resolve.csv"
GOLD = OUT_DIR / "label_pairs_gold.csv"
TEXT_COLS = ["profile_id", "old_posted_at", "old_text", "new_posted_at", "new_text"]
VALID = {"agree", "neutral", "contradiction"}


def load(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    for col in ("pair_id", "label"):
        if col not in rows[0]:
            sys.exit(f"{path}: missing column '{col}' (found {list(rows[0])})")
    return {r["pair_id"]: r for r in rows}


def norm(v):
    return (v or "").strip().lower()


ap = argparse.ArgumentParser()
ap.add_argument("step", choices=["list", "merge"])
ap.add_argument("--a", required=True, help="first annotator's label file (Khushi)")
ap.add_argument("--b", required=True, help="second annotator's label file (Priya)")
args = ap.parse_args()

A, B = load(args.a), load(args.b)
if set(A) != set(B):
    sys.exit(f"Pair ids differ: {len(set(A) ^ set(B))} not in both files")
ids = sorted(A, key=lambda x: int(x) if x.isdigit() else x)
disagree = [i for i in ids if norm(A[i]["label"]) != norm(B[i]["label"])]

if args.step == "list":
    with TODO.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["pair_id"] + TEXT_COLS + ["khushi_label", "priya_label", "gold_label", "note"])
        for i in disagree:
            w.writerow([i] + [A[i].get(c, "") for c in TEXT_COLS] +
                       [norm(A[i]["label"]), norm(B[i]["label"]), "", ""])
    print(f"{len(disagree)} of {len(ids)} pairs disagree -> {TODO}")
    print("Fill gold_label (agree / neutral / contradiction) together, then run 'merge'.")

else:
    todo = {r["pair_id"]: r for r in csv.DictReader(TODO.open(encoding="utf-8-sig"))}
    bad = [i for i in disagree if norm(todo.get(i, {}).get("gold_label")) not in VALID]
    if bad:
        sys.exit(f"{len(bad)} disagreements have no valid gold_label, e.g. {bad[:5]}")
    fields = [c for c in A[ids[0]].keys() if c != "label"] + ["khushi_label", "priya_label", "gold_label", "source"]
    n_changed = 0
    with GOLD.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for i in ids:
            row = dict(A[i])
            row.update(khushi_label=norm(A[i]["label"]), priya_label=norm(B[i]["label"]))
            if i in disagree:
                row.update(gold_label=norm(todo[i]["gold_label"]), source="adjudicated")
            else:
                row.update(gold_label=norm(A[i]["label"]), source="agreed")
            w.writerow(row)
    counts = {}
    for i in ids:
        g = norm(todo[i]["gold_label"]) if i in disagree else norm(A[i]["label"])
        counts[g] = counts.get(g, 0) + 1
    print(f"Wrote {GOLD}: {len(ids) - len(disagree)} agreed + {len(disagree)} adjudicated")
    print("Gold label counts:", counts)
