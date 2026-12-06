import os
from datetime import datetime

from fastapi import FastAPI
from pydantic import BaseModel
from sqlalchemy import create_engine, text
import logging
from rag.store import index_statement
from rag.routes import router as profiles_router
from check import router as check_router, create_flags_table

logger = logging.getLogger("api")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://sg_user:change_me@localhost:5433/statementguard",
)

engine = create_engine(DATABASE_URL)
app = FastAPI(title="RAG-NLI Contradiction API")
app.include_router(profiles_router)
app.include_router(check_router)

class StatementIn(BaseModel):
    source_id: str
    profile_id: str
    platform: str = "x"
    posted_at: datetime
    text: str


@app.on_event("startup")
def create_table():
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS statements (
                id          SERIAL PRIMARY KEY,
                source_id   TEXT UNIQUE NOT NULL,
                profile_id  TEXT NOT NULL,
                platform    TEXT NOT NULL DEFAULT 'x',
                posted_at   TIMESTAMPTZ NOT NULL,
                text        TEXT NOT NULL,
                created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """))
        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_statements_profile_time
                ON statements (profile_id, posted_at)
        """))
    create_flags_table()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ingest")
def ingest(s: StatementIn):
    with engine.begin() as conn:
        result = conn.execute(
            text("""
                INSERT INTO statements (source_id, profile_id, platform, posted_at, text)
                VALUES (:source_id, :profile_id, :platform, :posted_at, :text)
                ON CONFLICT (source_id) DO NOTHING
            """),
            s.model_dump(),
        )

    if result.rowcount != 1:
        return {"status": "duplicate", "source_id": s.source_id}

    try:
        indexed = index_statement(s.source_id, s.profile_id, s.posted_at, s.text)
    except Exception:
        logger.exception("indexing failed for %s", s.source_id)
        indexed = False

    return {"status": "inserted", "source_id": s.source_id, "indexed": indexed}