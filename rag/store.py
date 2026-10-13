"""
Shared RAG helpers: retrieve() and index_statement().

Used by the API (inside Docker) and by the local scripts. Host and port come from
environment variables, so the same code works on your laptop (localhost) and inside
Docker (QDRANT_HOST=qdrant). Light on purpose: no Postgres, no .env reading here.
"""

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from qdrant_client import QdrantClient  # noqa: E402
from qdrant_client.models import (  # noqa: E402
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

from shared.claim_filter import is_claim  # noqa: E402

COLLECTION = "statements"
MODEL_NAME = "all-MiniLM-L6-v2"

_model = None
_client = None


def get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(MODEL_NAME)
    return _model


def get_client(host=None, port=None):
    """First call decides the connection; later calls reuse it."""
    global _client
    if _client is None:
        _client = QdrantClient(
            host=host or os.environ.get("QDRANT_HOST", "localhost"),
            port=int(port or os.environ.get("QDRANT_PORT", "6333")),
            timeout=180,
        )
    return _client


def to_ts(posted_at) -> int:
    """posted_at (datetime or ISO string) -> unix seconds, UTC."""
    if isinstance(posted_at, str):
        posted_at = datetime.fromisoformat(posted_at.replace("Z", "+00:00"))
    if posted_at.tzinfo is None:
        posted_at = posted_at.replace(tzinfo=timezone.utc)
    return int(posted_at.timestamp())


def ensure_collection():
    client = get_client()
    if not client.collection_exists(COLLECTION):
        client.create_collection(
            collection_name=COLLECTION,
            vectors_config=VectorParams(size=384, distance=Distance.COSINE),
        )
    # safe to call repeatedly
    client.create_payload_index(COLLECTION, "profile_id", PayloadSchemaType.KEYWORD)
    client.create_payload_index(COLLECTION, "posted_at_ts", PayloadSchemaType.INTEGER)


def index_statement(source_id, profile_id, posted_at, text) -> bool:
    """Embed ONE new statement and store it. Returns False if it is not a claim.
    Same rules as embed_and_index.py: claim filter, id=int(source_id), posted_at_ts payload."""
    if not is_claim(text):
        return False
    ensure_collection()
    vector = get_model().encode(text).tolist()
    get_client().upsert(
        collection_name=COLLECTION,
        points=[
            PointStruct(
                id=int(source_id),
                vector=vector,
                payload={
                    "source_id": str(source_id),
                    "profile_id": profile_id,
                    "posted_at": str(posted_at),
                    "posted_at_ts": to_ts(posted_at),
                    "text": text,
                },
            )
        ],
    )
    return True


def retrieve(profile_id, query_text, before_ts, top_k=5, exclude_source_id=None, min_score=0.45):
    """Top_k most similar statements by the SAME profile, posted BEFORE before_ts (unix seconds).
    min_score: similarity cut-off (0.45 chosen on 450 labelled pairs; keeps ~98% of agree/contradict pairs)."""
    query_vector = get_model().encode(query_text).tolist()

    query_filter = Filter(
        must=[
            FieldCondition(key="profile_id", match=MatchValue(value=profile_id)),
            FieldCondition(key="posted_at_ts", range=Range(lt=int(before_ts))),
        ],
        must_not=(
            [HasIdCondition(has_id=[int(exclude_source_id)])] if exclude_source_id else None
        ),
    )

    response = get_client().query_points(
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
