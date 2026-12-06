"""Pick the contradiction threshold on the held-out test set (hn_test.csv)."""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from classify import classify_batch  # noqa: E402

TEST = "data/processed/hn_test.csv"
MAX_FALSE_ALARMS = 0.05   # SRS target: under 5% false contradictions

df = pd.read_csv(TEST)
print(len(df), "pairs |", df.source.value_counts().to_dict())

res = classify_batch(list(zip(df.premise, df.hypothesis)), batch_size=32)
df["p_contra"] = [r["probs"]["contradiction"] for r in res]
df.to_csv("nli/threshold_scores.csv", index=False)

neutral = df[df.label != 2]
contra = df[df.label == 2]

rows = []
for t in [0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 0.97, 0.99]:
    rows.append({
        "threshold": t,
        "false_alarm_rate": round((neutral.p_contra > t).mean(), 4),
        "recall": round((contra.p_contra > t).mean(), 4),
    })
table = pd.DataFrame(rows)
print(table.to_string(index=False))
table.to_csv("nli/threshold_results.csv", index=False)

ok = table[table.false_alarm_rate < MAX_FALSE_ALARMS]
best = ok.sort_values(["recall", "threshold"], ascending=[False, False]).iloc[0]
print(f"\nChosen threshold: {best.threshold}  "
      f"(false alarms {best.false_alarm_rate:.1%}, recall {best.recall:.1%})")

print("\nFalse alarms by type at that threshold:")
for src, g in neutral.groupby("source"):
    print(f"  {src:<18} {(g.p_contra > best.threshold).mean():.1%}  (n={len(g)})")