"""
Live demo of the RAG part: give a person, a sentence and a date -> earlier statements by the same person.

    python scripts/demo_retrieve.py --profile ted_cruz --query "China lied about the coronavirus" --before 2020-07-01
    python scripts/demo_retrieve.py --profile elizabeth_warren --query "Wall Street needs stronger rules" --before 2021-01-01 --k 5
"""

import argparse
import sys
import textwrap
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rag.store import get_client, retrieve  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--profile", required=True, help="profile_id, e.g. ted_cruz")
ap.add_argument("--query", required=True, help="the NEW statement")
ap.add_argument("--before", default=None, help="only earlier posts than this date (YYYY-MM-DD); default: now")
ap.add_argument("--k", type=int, default=5)
ap.add_argument("--min-score", type=float, default=0.45)
args = ap.parse_args()

get_client(host="localhost", port=6333)  # local demo always uses localhost
cutoff = (
    datetime.strptime(args.before, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    if args.before
    else datetime.now(timezone.utc)
)

print(f"\nPerson : {args.profile}")
print(f"New    : {args.query}")
print(f"Earlier than {cutoff:%Y-%m-%d}, top {args.k}, min similarity {args.min_score}\n")

hits = retrieve(args.profile, args.query, int(cutoff.timestamp()), top_k=args.k, min_score=args.min_score)
if not hits:
    print("No earlier statement above the similarity cut-off.")
for i, (score, text, posted_at, source_id) in enumerate(hits, start=1):
    print(f"{i}. score {score:.2f} | {str(posted_at)[:10]} | id {source_id}")
    print(textwrap.indent(textwrap.fill(text, 100), "   "))
    print()
