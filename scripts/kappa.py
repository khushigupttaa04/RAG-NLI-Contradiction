import pandas as pd

p = pd.read_csv("data/processed/label_pairs_priya.csv", dtype=str, keep_default_na=False)
k = pd.read_csv("data/processed/label_pairs_khushi.csv", dtype=str, keep_default_na=False)
norm = lambda s: s.str.strip().str.lower().replace({"contradiction": "contradict"})
a, b = norm(p["label"]), norm(k["label"])

po = (a == b).mean()                                                        # observed agreement
pe = sum((a == l).mean() * (b == l).mean() for l in ["agree", "neutral", "contradict"])  # chance agreement
print(f"pairs {len(a)} | agreement {po:.1%} | Cohen's kappa {(po - pe) / (1 - pe):.3f}")
print(pd.crosstab(a, b, rownames=["Priya"], colnames=["Khushi"]))
