"""Run the injected test through /check and report end-to-end results.

    python scripts/eval_injected.py                 # run and report
    python scripts/eval_injected.py --cleanup       # also delete the test flags afterwards
Needs: Docker up (API on :8000), venv with qdrant-client + sentence-transformers.
"""

import argparse
import csv
import json
import os
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rag.store import get_client, retrieve, to_ts  # noqa: E402

load_dotenv()
IN_FILES = [Path("data/processed/injected_khushi.csv"), Path("data/processed/injected_priya.csv")]
OUT = Path("data/processed/injected_results.csv")
API = "http://localhost:8000/check"


def check(payload):
    req = urllib.request.Request(API, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


ap = argparse.ArgumentParser()
ap.add_argument("--cleanup", action="store_true")
args = ap.parse_args()
get_client(host="localhost", port=6333)

rows = [r for p in IN_FILES for r in csv.DictReader(p.open(encoding="utf-8"))]
results = []
for r in rows:
    for kind, col in [("contradiction", "contra_text"), ("consistent", "consistent_text")]:
        text = (r[col] or "").strip()
        if not text:
            continue
        sid = f"inj-{r['case_id']}-{kind[:3]}"
        out = check({"source_id": sid, "profile_id": r["profile_id"],
                     "text": text, "posted_at": r["new_posted_at"]})
        retrieved = [h[3] for h in retrieve(r["profile_id"], text, to_ts(r["new_posted_at"]))]
        target_flag = next((f for f in out["flags"]
                            if f["earlier"]["source_id"] == r["earlier_source_id"]), None)
        results.append({
            "case_id": r["case_id"], "profile_id": r["profile_id"], "kind": kind,
            "contra_type": r["contra_type"] if kind == "contradiction" else "",
            "is_claim": out["is_claim"],
            "retrieved": r["earlier_source_id"] in retrieved,
            "flagged_target": target_flag is not None,
            "flagged_any": len(out["flags"]) > 0,
            "n_flags": len(out["flags"]),
            "confidence": target_flag["confidence"] if target_flag else "",
            "text": text,
        })
        print(f"{sid:<14} retrieved={results[-1]['retrieved']!s:<5} "
              f"flag_target={results[-1]['flagged_target']!s:<5} flags={len(out['flags'])}")

with OUT.open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
    w.writeheader()
    w.writerows(results)

con = [x for x in results if x["kind"] == "contradiction"]
cns = [x for x in results if x["kind"] == "consistent"]
pct = lambda a, b: f"{a}/{b} ({100 * a / b:.1f}%)" if b else "n/a"

tp = sum(x["flagged_target"] for x in con)
fp = sum(x["flagged_any"] for x in cns)
print("\n=== Injected-contradiction evaluation ===")
print("Contradictions caught (end-to-end recall):", pct(tp, len(con)))
print("  retrieval found the earlier tweet:     ", pct(sum(x["retrieved"] for x in con), len(con)))
print("  NLI flagged it, given retrieved:       ",
      pct(sum(x["flagged_target"] for x in con if x["retrieved"]), sum(x["retrieved"] for x in con)))
by = defaultdict(list)
for x in con:
    by[x["contra_type"]].append(x["flagged_target"])
for t, v in sorted(by.items()):
    print(f"  recall, {t:<8}", pct(sum(v), len(v)))
print("Consistent controls flagged (false-alarm rate):", pct(fp, len(cns)))
print("Precision (statement level):", pct(tp, tp + fp))
print("Not treated as claims:", sum(not x["is_claim"] for x in results))
print("Saved per-statement results to", OUT)

if args.cleanup:
    conn = psycopg2.connect(host="localhost", port=5433, dbname=os.getenv("POSTGRES_DB", "statementguard"),
                            user=os.getenv("POSTGRES_USER", "sg_user"),
                            password=os.getenv("POSTGRES_PASSWORD", "sg_user"))
    with conn, conn.cursor() as cur:
        cur.execute("DELETE FROM flags WHERE new_source_id LIKE 'inj-%%'")
        print("Deleted", cur.rowcount, "test flags")
    conn.close()