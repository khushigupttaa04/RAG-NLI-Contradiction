"""
Bulk indexing of ALL statements from Postgres into Qdrant (Priya).
retrieve() and the Qdrant/model helpers now live in rag/store.py (shared with the API).

Run from the project root, venv active, docker compose up:
    python rag/embed_and_index.py              # index everything (skips what is already indexed)
    python rag/embed_and_index.py --limit 2000 # quick test on 2000 rows
    python rag/embed_and_index.py --force      # re-embed even if already indexed
"""

import argparse
import os
import sys
import time
from pathlib import Path

import psycopg2
from dotenv import load_dotenv
from qdrant_client.models import PointIdsList, PointStruct

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
# retrieve and to_ts are re-exported here so older code (`from rag.embed_and_index import retrieve`) keeps working
from rag.store import (  # noqa: E402,F401
    COLLECTION,
    ensure_collection,
    get_client,
    get_model,
    retrieve,
    to_ts,
)
from shared.claim_filter import is_claim  # noqa: E402

load_dotenv()

BATCH_SIZE = 256

PG_CONN = dict(
    host="localhost",
    port=5433,
    dbname="statementguard",
    user="sg_user",
    password=os.environ.get("POSTGRES_PASSWORD", "sg_user"),
)

embedder = get_model()
qdrant = get_client(host="localhost", port=6333)  # local runs always use localhost


def fetch_statements(limit=None):
    conn = psycopg2.connect(**PG_CONN)
    cur = conn.cursor()
    sql = "SELECT source_id, profile_id, posted_at, text FROM statements ORDER BY posted_at"
    if limit:
        sql += f" LIMIT {int(limit)}"
    cur.execute(sql)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows


def upsert_with_retry(points, tries=5):
    for attempt in range(1, tries + 1):
        try:
            qdrant.upsert(collection_name=COLLECTION, points=points)
            return
        except Exception as e:
            if attempt == tries:
                raise
            wait = 10 * attempt
            print(f"upsert failed ({type(e).__name__}); retry {attempt}/{tries - 1} in {wait}s")
            time.sleep(wait)


def build_index(limit=None, force=False):
    rows = fetch_statements(limit)
    print(f"Fetched {len(rows)} statements from Postgres")

    total = len(rows)
    kept = [r for r in rows if is_claim(r[3])]
    dropped_ids = [int(r[0]) for r in rows if not is_claim(r[3])]
    rows = kept
    print(f"Claim filter: kept {len(kept)} of {total} ({100 * len(kept) / max(total, 1):.1f}%), dropped {len(dropped_ids)}")

    ensure_collection()

    # remove non-claims that an earlier run already put in Qdrant (no re-embedding needed)
    for j in range(0, len(dropped_ids), 1000):
        qdrant.delete(COLLECTION, points_selector=PointIdsList(points=dropped_ids[j : j + 1000]))
    if dropped_ids:
        print(f"Removed up to {len(dropped_ids)} non-claim points from Qdrant")

    for i in range(0, len(rows), BATCH_SIZE):
        batch = rows[i : i + BATCH_SIZE]
        if not force:
            # resume: skip points already in Qdrant (ids are stable)
            found = qdrant.retrieve(
                COLLECTION,
                ids=[int(r[0]) for r in batch],
                with_payload=False,
                with_vectors=False,
            )
            have = {p.id for p in found}
            batch = [r for r in batch if int(r[0]) not in have]
            if not batch:
                if (i // BATCH_SIZE) % 40 == 0:
                    print(f"Already indexed, skipping {i}/{len(rows)}")
                continue
        embeddings = embedder.encode([r[3] for r in batch], show_progress_bar=False)
        points = [
            PointStruct(
                id=int(source_id),
                vector=emb.tolist(),
                payload={
                    "source_id": str(source_id),
                    "profile_id": profile_id,
                    "posted_at": str(posted_at),
                    "posted_at_ts": to_ts(posted_at),
                    "text": text,
                },
            )
            for (source_id, profile_id, posted_at, text), emb in zip(batch, embeddings)
        ]
        upsert_with_retry(points)
        print(f"Indexed {i + len(batch)}/{len(rows)}")

    print("Done indexing all statements into Qdrant.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="index only N rows (testing)")
    ap.add_argument("--force", action="store_true", help="re-embed even if already indexed")
    args = ap.parse_args()
    build_index(args.limit, args.force)
