"""Resolve labelling disagreements into a gold label set, without touching the original files.

Step 1 - list the disagreements:
    python scripts/adjudicate.py list --a <khushi_labels.csv> --b <priya_labels.csv>
    -> data/processed/disagreements_to_resolve.csv   (fill gold_relevant, gold_label together)

Step 2 - build the gold file once every disagreement has a gold value:
    python scripts/adjudicate.py merge --a <khushi_labels.csv> --b <priya_labels.csv>
    -> data/processed/label_pairs_gold.csv
"""

import argparse
import csv
import sys
from pathlib import Path

OUT_DIR = Path("data/processed")
TODO = OUT_DIR / "disagreements_to_resolve.csv"
GOLD = OUT_DIR / "label_pairs_gold.csv"
TEXT_COLS = ["profile_id", "old_text", "new_text"]


def load(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    for col in ("pair_id", "relevant", "label"):
        if col not in rows[0]:
            sys.exit(f"{path}: missing column '{col}' (found {list(rows[0])})")
    return {r["pair_id"]: r for r in rows}


def norm(v):
    return (v or "").strip().lower()


ap = argparse.ArgumentParser()
ap.add_argument("step", choices=["list", "merge"])
ap.add_argument("--a", required=True, help="first annotator's label file")
ap.add_argument("--b", required=True, help="second annotator's label file")
args = ap.parse_args()

A, B = load(args.a), load(args.b)
if set(A) != set(B):
    sys.exit(f"Pair ids differ: {len(set(A) ^ set(B))} not in both files")
ids = sorted(A, key=lambda x: int(x) if x.isdigit() else x)
disagree = [i for i in ids if norm(A[i]["relevant"]) != norm(B[i]["relevant"])
            or norm(A[i]["label"]) != norm(B[i]["label"])]

if args.step == "list":
    with TODO.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["pair_id"] + TEXT_COLS + ["a_relevant", "a_label", "b_relevant", "b_label",
                                              "gold_relevant", "gold_label", "note"])
        for i in disagree:
            w.writerow([i] + [A[i].get(c, "") for c in TEXT_COLS] +
                       [A[i]["relevant"], A[i]["label"], B[i]["relevant"], B[i]["label"], "", "", ""])
    print(f"{len(disagree)} of {len(ids)} pairs disagree -> {TODO}")
    print("Fill gold_relevant (yes/no) and gold_label (agree/neutral/contradict) together, then run 'merge'.")

else:
    todo = {r["pair_id"]: r for r in csv.DictReader(TODO.open(encoding="utf-8-sig"))}
    missing = [i for i in disagree if not norm(todo.get(i, {}).get("gold_label"))]
    if missing:
        sys.exit(f"{len(missing)} disagreements still have no gold_label, e.g. {missing[:5]}")
    fields = list(A[ids[0]].keys()) + ["gold_relevant", "gold_label", "source"]
    with GOLD.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for i in ids:
            row = dict(A[i])
            if i in todo and i in disagree:
                row.update(gold_relevant=norm(todo[i]["gold_relevant"]),
                           gold_label=norm(todo[i]["gold_label"]), source="adjudicated")
            else:
                row.update(gold_relevant=norm(A[i]["relevant"]),
                           gold_label=norm(A[i]["label"]), source="agreed")
            w.writerow(row)
    print(f"Wrote {GOLD}: {len(ids) - len(disagree)} agreed + {len(disagree)} adjudicated")
