"""Contradiction check and flag review endpoints.

POST  /check            retrieve earlier statements -> NLI -> save flags above threshold
GET   /flags            list flags (filters: profile_id, status, min_confidence)
PATCH /flags/{flag_id}  reviewer confirms or dismisses a flag
"""

import os
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import create_engine, text

from nli.classify import classify_batch
from rag.store import retrieve, to_ts
from shared.claim_filter import is_claim

THRESHOLD = float(os.getenv("CONTRA_THRESHOLD", "0.9"))
TOP_K = 5
STATUSES = {"unreviewed", "confirmed", "dismissed"}

engine = create_engine(os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://sg_user:change_me@localhost:5433/statementguard",
))
router = APIRouter()

CREATE_FLAGS = """
CREATE TABLE IF NOT EXISTS flags (
    id              SERIAL PRIMARY KEY,
    profile_id      TEXT NOT NULL,
    new_source_id   TEXT,
    new_text        TEXT NOT NULL,
    new_posted_at   TIMESTAMPTZ NOT NULL,
    old_source_id   TEXT NOT NULL,
    old_text        TEXT NOT NULL,
    old_posted_at   TIMESTAMPTZ NOT NULL,
    similarity      REAL,
    p_entailment    REAL,
    p_neutral       REAL,
    p_contradiction REAL,
    label           TEXT,
    status          TEXT NOT NULL DEFAULT 'unreviewed',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    reviewed_at     TIMESTAMPTZ,
    UNIQUE (new_source_id, old_source_id)
)
"""

INSERT_FLAG = """
INSERT INTO flags (profile_id, new_source_id, new_text, new_posted_at,
                   old_source_id, old_text, old_posted_at, similarity,
                   p_entailment, p_neutral, p_contradiction, label)
VALUES (:profile_id, :new_source_id, :new_text, :new_posted_at,
        :old_source_id, :old_text, :old_posted_at, :similarity,
        :p_ent, :p_neu, :p_con, :label)
ON CONFLICT (new_source_id, old_source_id) DO UPDATE SET
    similarity = EXCLUDED.similarity, p_entailment = EXCLUDED.p_entailment,
    p_neutral = EXCLUDED.p_neutral, p_contradiction = EXCLUDED.p_contradiction,
    label = EXCLUDED.label
RETURNING *
"""


def create_flags_table():
    with engine.begin() as conn:
        conn.execute(text(CREATE_FLAGS))


class CheckIn(BaseModel):
    source_id: Optional[str] = None
    profile_id: str
    text: str
    posted_at: datetime


class ReviewIn(BaseModel):
    status: Literal["confirmed", "dismissed"]


def _dt(value):
    """datetime or ISO string -> timezone-aware UTC datetime."""
    if not isinstance(value, datetime):
        value = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _iso(value):
    return None if value is None else _dt(value).isoformat().replace("+00:00", "Z")


def _flag_out(r):
    """DB row -> the JSON format agreed with the dashboard."""
    return {
        "flag_id": r["id"],
        "profile_id": r["profile_id"],
        "new": {"source_id": r["new_source_id"], "text": r["new_text"],
                "posted_at": _iso(r["new_posted_at"])},
        "earlier": {"source_id": r["old_source_id"], "text": r["old_text"],
                    "posted_at": _iso(r["old_posted_at"])},
        "days_apart": (_dt(r["new_posted_at"]) - _dt(r["old_posted_at"])).days,
        "similarity": round(r["similarity"], 3),
        "label": r["label"],
        "probs": {"entailment": round(r["p_entailment"], 4),
                  "neutral": round(r["p_neutral"], 4),
                  "contradiction": round(r["p_contradiction"], 4)},
        "confidence": round(r["p_contradiction"], 4),
        "status": r["status"],
        "created_at": _iso(r["created_at"]),
        "reviewed_at": _iso(r["reviewed_at"]),
    }


@router.post("/check")
def check(s: CheckIn):
    out = {"profile_id": s.profile_id, "threshold": THRESHOLD,
           "is_claim": True, "pairs_checked": 0, "flags": []}

    if not is_claim(s.text):
        out["is_claim"] = False
        return out

    exclude = s.source_id if s.source_id and s.source_id.isdigit() else None
    past = retrieve(s.profile_id, s.text, before_ts=to_ts(s.posted_at),
                    top_k=TOP_K, exclude_source_id=exclude)
    out["pairs_checked"] = len(past)
    if not past:
        return out

    # premise = earlier statement, hypothesis = new statement
    results = classify_batch([(old_text, s.text) for _, old_text, _, _ in past])

    with engine.begin() as conn:
        for (score, old_text, old_posted, old_id), r in zip(past, results):
            p = r["probs"]
            if p["contradiction"] <= THRESHOLD:
                continue
            row = conn.execute(text(INSERT_FLAG), {
                "profile_id": s.profile_id, "new_source_id": s.source_id,
                "new_text": s.text, "new_posted_at": _dt(s.posted_at),
                "old_source_id": str(old_id), "old_text": old_text,
                "old_posted_at": _dt(old_posted), "similarity": float(score),
                "p_ent": p["entailment"], "p_neu": p["neutral"],
                "p_con": p["contradiction"], "label": r["label"],
            }).mappings().one()
            out["flags"].append(_flag_out(row))
    return out


@router.get("/flags")
def list_flags(profile_id: Optional[str] = None, status: Optional[str] = None,
               min_confidence: float = 0.0, limit: int = 50, offset: int = 0):
    if status and status not in STATUSES:
        raise HTTPException(422, f"status must be one of {sorted(STATUSES)}")

    where = ["p_contradiction >= :minc"]
    params = {"minc": min_confidence, "limit": max(1, min(limit, 200)),
              "offset": max(0, offset)}
    if profile_id:
        where.append("profile_id = :pid")
        params["pid"] = profile_id
    if status:
        where.append("status = :status")
        params["status"] = status
    clause = " AND ".join(where)   # fixed strings only; values are bound

    with engine.connect() as conn:
        total = conn.execute(text(f"SELECT count(*) FROM flags WHERE {clause}"),
                             params).scalar_one()
        rows = conn.execute(text(
            f"SELECT * FROM flags WHERE {clause} "
            "ORDER BY created_at DESC, id DESC LIMIT :limit OFFSET :offset"),
            params).mappings().all()
    return {"total": total, "items": [_flag_out(r) for r in rows]}


@router.patch("/flags/{flag_id}")
def review_flag(flag_id: int, body: ReviewIn):
    with engine.begin() as conn:
        row = conn.execute(text(
            "UPDATE flags SET status = :s, reviewed_at = now() "
            "WHERE id = :id RETURNING *"),
            {"s": body.status, "id": flag_id}).mappings().first()
    if row is None:
        raise HTTPException(404, "flag not found")
    return _flag_out(row)