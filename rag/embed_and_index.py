"""
Week 5 (Priya/RAG): Embed all statements and store them in Qdrant.

Run from inside your activated venv, with docker compose up already running:
    python rag/embed_and_index.py

Reads from the Postgres 'statements' table (populated by the n8n ingestion
pipeline), embeds each statement's text with MiniLM, and upserts into Qdrant
with profile_id and posted_at as payload -- so later retrieval can be
filtered to "same person, earlier posts only" (per project scope).
"""

import os
import psycopg2
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct

load_dotenv()

COLLECTION = "statements"
BATCH_SIZE = 256

# Postgres connection -- matches docker-compose.yml (port 5433 on host, sg_user/statementguard)
PG_CONN = dict(
    host="localhost",
    port=5433,
    dbname="statementguard",
    user="sg_user",
    password=os.environ.get("POSTGRES_PASSWORD", "change_me"),  
)

embedder = SentenceTransformer("all-MiniLM-L6-v2")
qdrant = QdrantClient(host="localhost", port=6333)


def fetch_statements():
    """Pull all statements from Postgres: id, profile_id, posted_at, text."""
    conn = psycopg2.connect(**PG_CONN)
    cur = conn.cursor()
    cur.execute("SELECT source_id, profile_id, posted_at, text FROM statements;")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows


def build_index():
    rows = fetch_statements()
    print(f"Fetched {len(rows)} statements from Postgres")

    qdrant.recreate_collection(
        collection_name=COLLECTION,
        vectors_config=VectorParams(size=384, distance=Distance.COSINE),
    )

    for i in range(0, len(rows), BATCH_SIZE):
        batch = rows[i : i + BATCH_SIZE]
        texts = [r[3] for r in batch]
        embeddings = embedder.encode(texts, show_progress_bar=False)

        points = [
            PointStruct(
                id=idx + i,
                vector=emb.tolist(),
                payload={
                    "source_id": source_id,
                    "profile_id": profile_id,
                    "posted_at": str(posted_at),
                    "text": text,
                },
            )
            for idx, ((source_id, profile_id, posted_at, text), emb) in enumerate(zip(batch, embeddings))
        ]
        qdrant.upsert(collection_name=COLLECTION, points=points)
        print(f"Indexed {i + len(batch)}/{len(rows)}")

    print("Done indexing all statements into Qdrant.")


def retrieve(profile_id: str, query_text: str, top_k: int = 5, exclude_source_id: str = None):
    """Week 6 preview: retrieve top_k earlier statements BY THE SAME PROFILE only."""
    from qdrant_client.models import Filter, FieldCondition, MatchValue

    query_vector = embedder.encode(query_text).tolist()
    must_conditions = [FieldCondition(key="profile_id", match=MatchValue(value=profile_id))]

    hits = qdrant.search(
        collection_name=COLLECTION,
        query_vector=query_vector,
        query_filter=Filter(must=must_conditions),
        limit=top_k,
    )
    return [
        (hit.score, hit.payload["text"], hit.payload["posted_at"], hit.payload["source_id"])
        for hit in hits
        if hit.payload["source_id"] != exclude_source_id
    ]


if __name__ == "__main__":
    build_index()
