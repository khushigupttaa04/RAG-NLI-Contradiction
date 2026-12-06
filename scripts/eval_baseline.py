"""Baseline and threshold analysis for the injected-contradiction test.

Runs the same 60 cases (contradiction + consistent control each) three ways,
directly with the retriever and the NLI model (no API, nothing saved to the flags table):

  oracle     the true earlier tweet is given to NLI      -> how good is NLI alone
  retrieval  top-5 retrieved earlier tweets (the system) -> what the system does
  random     5 random earlier tweets by the same person  -> no-retrieval baseline

For each it reports, at thresholds 0.5 / 0.7 / 0.9:
  recall       contradictions where the TRUE earlier tweet scored above the threshold
  any-flag     statements where ANY checked pair scored above it (contradictions / controls)

Usage (from the repo root, with docker compose up):
    python scripts/eval_baseline.py
Output: data/processed/baseline_results.csv (one row per statement and method)
"""

import csv
import os
import random
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from qdrant_client import QdrantClient, models  # noqa: E402
from rag.store import retrieve                  # noqa: E402
from nli.classify import classify_batch         # noqa: E402

IN_FILES = [Path("data/processed/injected_khushi.csv"), Path("data/processed/injected_priya.csv")]
OUT = Path("data/processed/baseline_results.csv")
THRESHOLDS = [0.5, 0.7, 0.9]
K = 5
random.seed(42)


def ts(value):
    return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())


# ---------------------------------------------------------------- load cases
cases = []
for f in IN_FILES:
    for r in csv.DictReader(f.open(encoding="utf-8-sig")):
        cases.append(r)
print(f"Loaded {len(cases)} cases from {len(IN_FILES)} files")

# ---------------------------------------------------------------- Qdrant (for random sampling)
client = QdrantClient(host=os.getenv("QDRANT_HOST", "localhost"), port=int(os.getenv("QDRANT_PORT", 6333)))
if client.get_collections().collections and os.getenv("QDRANT_COLLECTION") is None:
    names = [c.name for c in client.get_collections().collections]
    if len(names) != 1:
        sys.exit(f"Several collections {names}; set QDRANT_COLLECTION")
    COLLECTION = names[0]
else:
    COLLECTION = os.environ["QDRANT_COLLECTION"]

pool_cache = {}


def profile_pool(profile_id):
    """All indexed claims of one profile: list of (ts, text, source_id)."""
    if profile_id not in pool_cache:
        pts, offset = [], None
        flt = models.Filter(must=[models.FieldCondition(key="profile_id", match=models.MatchValue(value=profile_id))])
        while True:
            batch, offset = client.scroll(COLLECTION, scroll_filter=flt, limit=2000, offset=offset,
                                          with_payload=["posted_at_ts", "text"], with_vectors=False)
            pts += [(p.payload["posted_at_ts"], p.payload["text"], str(p.id)) for p in batch]
            if offset is None:
                break
        pool_cache[profile_id] = pts
        print(f"  pool {profile_id}: {len(pts):,} claims")
    return pool_cache[profile_id]


# ---------------------------------------------------------------- build pairs
statements = []   # one per (case, kind)
for c in cases:
    for kind, text in (("contradiction", c["contra_text"]), ("consistent", c["consistent_text"])):
        statements.append(dict(case_id=c["case_id"], profile_id=c["profile_id"], kind=kind,
                               contra_type=c["contra_type"] if kind == "contradiction" else "",
                               text=text, before=ts(c["new_posted_at"]),
                               target_id=str(c["earlier_source_id"]), target_text=c["earlier_text"]))

for s in statements:
    # retrieval (the real system)
    hits = retrieve(s["profile_id"], s["text"], s["before"], top_k=K)
    s["retrieval"] = [(h[1], str(h[3])) for h in hits]
    # random earlier claims by the same person
    earlier = [p for p in profile_pool(s["profile_id"]) if p[0] < s["before"]]
    s["random"] = [(t, sid) for _, t, sid in random.sample(earlier, min(K, len(earlier)))]
    # oracle: just the true earlier tweet
    s["oracle"] = [(s["target_text"], s["target_id"])]

found = sum(any(sid == s["target_id"] for _, sid in s["retrieval"]) for s in statements if s["kind"] == "contradiction")
print(f"Sanity check: retrieval found the earlier tweet for {found}/{len(cases)} contradictions "
      f"(eval_injected.py reported 48/60)")

# ---------------------------------------------------------------- score all pairs in one batch
METHODS = ["oracle", "retrieval", "random"]
pairs, index = [], []
for si, s in enumerate(statements):
    for m in METHODS:
        for text, sid in s[m]:
            pairs.append((text, s["text"]))   # premise = earlier, hypothesis = new
            index.append((si, m, sid))
print(f"Scoring {len(pairs)} pairs with the NLI model ...")
probs = classify_batch(pairs)

scores = defaultdict(list)          # (si, method) -> [(sid, p_contra)]
for (si, m, sid), r in zip(index, probs):
    scores[(si, m)].append((sid, r["probs"]["contradiction"]))

# ---------------------------------------------------------------- per-statement results
rows = []
for si, s in enumerate(statements):
    for m in METHODS:
        sc = scores[(si, m)]
        p_target = max([p for sid, p in sc if sid == s["target_id"]], default=None)
        p_max = max([p for _, p in sc], default=0.0)
        rows.append(dict(case_id=s["case_id"], profile_id=s["profile_id"], kind=s["kind"],
                         contra_type=s["contra_type"], method=m,
                         target_checked=p_target is not None,
                         p_contra_target="" if p_target is None else round(p_target, 4),
                         p_contra_max=round(p_max, 4), text=s["text"]))

with OUT.open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)


# ---------------------------------------------------------------- summary
def pct(a, b):
    return f"{a}/{b} ({100 * a / b:.1f}%)" if b else "-"


con = [r for r in rows if r["kind"] == "contradiction"]
ctl = [r for r in rows if r["kind"] == "consistent"]
n = len(cases)

print("\n=== Recall: true earlier tweet scored above threshold (60 contradictions) ===")
print(f"{'method':<10}" + "".join(f"{'t=' + str(t):>18}" for t in THRESHOLDS))
for m in METHODS:
    line = f"{m:<10}"
    for t in THRESHOLDS:
        hit = sum(1 for r in con if r["method"] == m and r["p_contra_target"] != "" and r["p_contra_target"] > t)
        line += f"{pct(hit, n):>18}"
    print(line)

print("\n=== Any flag raised (contradictions | consistent controls) ===")
for m in METHODS:
    line = f"{m:<10}"
    for t in THRESHOLDS:
        a = sum(1 for r in con if r["method"] == m and r["p_contra_max"] > t)
        b = sum(1 for r in ctl if r["method"] == m and r["p_contra_max"] > t)
        line += f"   t={t}: {a:>2}/{n} | {b:>2}/{n}"
    print(line)

print("\n=== Oracle recall by type ===")
for typ in sorted({r["contra_type"] for r in con}):
    sub = [r for r in con if r["method"] == "oracle" and r["contra_type"] == typ]
    print(f"{typ:<9}" + "".join(
        f"   t={t}: {pct(sum(1 for r in sub if r['p_contra_target'] > t), len(sub))}" for t in THRESHOLDS))

print(f"\nSaved {len(rows)} rows to {OUT}")
