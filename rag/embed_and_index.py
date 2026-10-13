"""
RAG indexing + retrieval (Priya).

Run from the project root, venv active, docker compose up:
    python rag/embed_and_index.py              # index everything
    python rag/embed_and_index.py --limit 2000 # quick test on 2000 rows

What changed (per Khushi's review):
  1. posted_at_ts (int) stored in payload -> earlier-only filter
  2. stable point id = int(source_id) -> re-runs and /ingest never clash
  3. payload indexes on profile_id and posted_at_ts -> fast filtered search
  4. no recreate_collection / search (deprecated) -> collection_exists, create_collection, query_points
  5. exclude_source_id is part of the filter (must_not HasId), so top_k is always full
  6. is_claim filter hook so greetings/promos are not indexed
"""

import argparse
import os
import sys
import time
from pathlib import Path
from datetime import datetime, timezone

import psycopg2
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.models import (
    PointIdsList,
    Distance,
    FieldCondition,
    Filter,
    HasIdCondition,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    Range,
    VectorParams,
)
from sentence_transformers import SentenceTransformer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from shared.claim_filter import is_claim  # noqa: E402

load_dotenv()

COLLECTION = "statements"
BATCH_SIZE = 256

PG_CONN = dict(
    host="localhost",
    port=5433,
    dbname="statementguard",
    user="sg_user",
    password=os.environ.get("POSTGRES_PASSWORD", "sg_user"),
)

embedder = SentenceTransformer("all-MiniLM-L6-v2")
qdrant = QdrantClient(host="localhost", port=6333, timeout=180)


def to_ts(posted_at) -> int:
    """posted_at (datetime or ISO string) -> unix seconds, UTC."""
    if isinstance(posted_at, str):
        posted_at = datetime.fromisoformat(posted_at.replace("Z", "+00:00"))
    if posted_at.tzinfo is None:
        posted_at = posted_at.replace(tzinfo=timezone.utc)
    return int(posted_at.timestamp())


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


def ensure_collection():
    if not qdrant.collection_exists(COLLECTION):
        qdrant.create_collection(
            collection_name=COLLECTION,
            vectors_config=VectorParams(size=384, distance=Distance.COSINE),
        )
    # safe to call repeatedly
    qdrant.create_payload_index(COLLECTION, "profile_id", PayloadSchemaType.KEYWORD)
    qdrant.create_payload_index(COLLECTION, "posted_at_ts", PayloadSchemaType.INTEGER)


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


def retrieve(profile_id, query_text, before_ts, top_k=5, exclude_source_id=None, min_score=0.45):
    """Top_k most similar statements by the SAME profile, posted BEFORE before_ts (unix seconds).
    min_score: similarity cut-off (0.45 chosen on 450 labelled pairs; keeps ~98% of agree/contradict pairs)."""
    query_vector = embedder.encode(query_text).tolist()

    query_filter = Filter(
        must=[
            FieldCondition(key="profile_id", match=MatchValue(value=profile_id)),
            FieldCondition(key="posted_at_ts", range=Range(lt=int(before_ts))),
        ],
        must_not=(
            [HasIdCondition(has_id=[int(exclude_source_id)])] if exclude_source_id else None
        ),
    )

    response = qdrant.query_points(
        collection_name=COLLECTION,
        query=query_vector,
        query_filter=query_filter,
        limit=top_k,
        score_threshold=min_score,
    )
    return [
        (p.score, p.payload["text"], p.payload["posted_at"], p.payload["source_id"])
        for p in response.points
    ]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="index only N rows (testing)")
    ap.add_argument("--force", action="store_true", help="re-embed even if already indexed")
    args = ap.parse_args()
    build_index(args.limit, args.force)
