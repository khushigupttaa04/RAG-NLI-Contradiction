"""
Profile endpoints for the dashboard (Priya): profile list/search, profile summary, timeline.

Plug into the API with two lines in api/main.py (Khushi):
    from rag.routes import router as profiles_router
    app.include_router(profiles_router)

Database connection: DATABASE_URL if set, otherwise POSTGRES_HOST / PORT / DB / USER / PASSWORD
(defaults match a local run). If api/main.py already has its own connection helper, swap get_conn().
"""

import os
from datetime import date, timedelta
from typing import Optional

import psycopg2
from fastapi import APIRouter, HTTPException, Query
from psycopg2.extras import RealDictCursor

router = APIRouter(prefix="/profiles", tags=["profiles"])


def get_conn():
    dsn = os.environ.get("DATABASE_URL")
    if dsn:
        dsn = dsn.replace("postgresql+psycopg://", "postgresql://")
        return psycopg2.connect(dsn)
    return psycopg2.connect(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=int(os.environ.get("POSTGRES_PORT", "5433")),
        dbname=os.environ.get("POSTGRES_DB", "statementguard"),
        user=os.environ.get("POSTGRES_USER", "sg_user"),
        password=os.environ.get("POSTGRES_PASSWORD", "sg_user"),
    )


def _fetch(sql, params=()):
    conn = get_conn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            return cur.fetchall()
    finally:
        conn.close()


SUMMARY_SQL = """
SELECT p.profile_id, p.name, p.party, p.chamber,
       COUNT(s.source_id) AS statements,
       MIN(s.posted_at)   AS first_post,
       MAX(s.posted_at)   AS last_post
FROM profiles p
LEFT JOIN statements s ON s.profile_id = p.profile_id
{where}
GROUP BY p.profile_id, p.name, p.party, p.chamber
ORDER BY p.name
"""


@router.get("")
def list_profiles(
    q: Optional[str] = Query(None, description="search in name or profile_id"),
    party: Optional[str] = None,
    chamber: Optional[str] = None,
):
    conds, params = [], []
    if q:
        conds.append("(p.name ILIKE %s OR p.profile_id ILIKE %s)")
        params += [f"%{q}%", f"%{q}%"]
    if party:
        conds.append("p.party = %s")
        params.append(party)
    if chamber:
        conds.append("p.chamber = %s")
        params.append(chamber)
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    return _fetch(SUMMARY_SQL.format(where=where), params)


def _get_profile(profile_id: str):
    rows = _fetch(SUMMARY_SQL.format(where="WHERE p.profile_id = %s"), [profile_id])
    if not rows:
        raise HTTPException(status_code=404, detail=f"unknown profile_id: {profile_id}")
    return rows[0]


@router.get("/{profile_id}")
def get_profile(profile_id: str):
    return _get_profile(profile_id)


@router.get("/{profile_id}/timeline")
def get_timeline(
    profile_id: str,
    start: Optional[date] = Query(None, description="YYYY-MM-DD, inclusive"),
    end: Optional[date] = Query(None, description="YYYY-MM-DD, inclusive"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """Newest-first page of a profile's statements, plus statements-per-month counts for the chart."""
    _get_profile(profile_id)  # 404 if unknown

    conds, params = ["profile_id = %s"], [profile_id]
    if start:
        conds.append("posted_at >= %s")
        params.append(start)
    if end:
        conds.append("posted_at < %s")
        params.append(end + timedelta(days=1))
    where = " AND ".join(conds)

    total = _fetch(f"SELECT COUNT(*) AS n FROM statements WHERE {where}", params)[0]["n"]
    items = _fetch(
        f"SELECT source_id, posted_at, text FROM statements WHERE {where} "
        f"ORDER BY posted_at DESC, source_id LIMIT %s OFFSET %s",
        params + [limit, offset],
    )
    monthly = _fetch(
        f"SELECT to_char(date_trunc('month', posted_at AT TIME ZONE 'UTC'), 'YYYY-MM') AS month, "
        f"COUNT(*) AS count FROM statements WHERE {where} GROUP BY 1 ORDER BY 1",
        params,
    )
    return {
        "profile_id": profile_id,
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": items,
        "monthly": monthly,
    }
