# RAG + NLI Contradiction Detection for Social Media Statements

B.Tech Major Project · AIML · UPES Dehradun
**Team:** Khushi Gupta, Priya Mehta · **Mentor:** Dr. Saurabh Shanu

## Problem

No automated tool checks whether a public figure's new post contradicts what they said months earlier. Fact-checkers do this by hand.

This system takes each new post by a tracked profile, **retrieves** that person's earlier statements on the same topic (RAG), **classifies** each pair as agreement / neutral / contradiction with a confidence score (NLI), and shows flagged pairs side by side for a human to judge.

## Architecture

```
statements CSV ──► replay.py ──► n8n (Webhook → If → HTTP) ──► FastAPI /ingest ──► PostgreSQL
                                                                   │
                                     (Phase 2)  Qdrant ◄── embed ──┤
                                                NLI model ◄────────┤ /check
                                     (Phase 3)  React dashboard ◄──┘
```

| Service | Port (host → container) | Role |
|---|---|---|
| PostgreSQL 16 | 5433 → 5432 | Stores statements |
| Qdrant | 6333 | Vector search |
| n8n | 5678 | Ingestion workflow |
| FastAPI | 8000 | `/health`, `/ingest` (later `/check`) |

## Repository structure

```
api/        FastAPI service (main.py, Dockerfile, requirements.txt)
n8n/        Exported n8n workflow (import into your local n8n)
scripts/    Data pipeline: download, eda, build_profiles, clean, replay
rag/        Embeddings, Qdrant indexing, retrieval        (Priya)
nli/        NLI model training and inference              (Khushi)
shared/     Data contract between rag/ and nli/
data/raw/        Raw tweets (git-ignored)
data/processed/  profiles.csv, statements_2020.csv
```

## Quick start

```bash
git clone https://github.com/khushigupttaa04/RAG-NLI-Contradiction.git
cd RAG-NLI-Contradiction
python -m venv venv && source venv/Scripts/activate   # Windows Git Bash
pip install -r requirements.txt
cp .env.example .env                                  # fill in values
docker compose up -d --build
curl http://localhost:8000/health                     # {"status":"ok"}
```

Then open http://localhost:5678, import `n8n/ingest_workflow.json`, click **Publish**, and test:

```bash
python scripts/replay.py --limit 5
```

## Data

**Source:** [Congress Tweets](https://github.com/alexlitel/congresstweets), 2020 (2019 and 2021 planned).
**Selected profiles:** 24 members of Congress (12 R, 11 D, 1 I; 11 Senate, 13 House).

| Cleaning step | Rows |
|---|---|
| Raw tweets (2020) | 1,018,281 |
| 24 selected members | 134,538 |
| Retweets removed | 96,124 |
| Short replies removed | 94,708 |
| Under 5 words removed | **88,074** |

**Record format:** `source_id, profile_id, platform, posted_at, text` (UTC timestamps).

To rebuild from raw data: `python scripts/download.py` → `build_profiles.py` → `clean.py`.

## Status

- [x] **Phase 1 — Ingestion** (weeks 1–4): pipeline live, end-to-end tested, duplicate-safe
- [ ] **Phase 2 — RAG + NLI** (weeks 5–8): embeddings, retrieval, fine-tuned NLI model, `/check`
- [ ] **Phase 3 — Dashboard** (weeks 9–11): React timeline + evidence view
- [ ] **Phase 4 — Evaluation** (weeks 12–13): precision / recall / F1, baseline, failure analysis

## Working together

- `git pull --rebase origin main` before every session.
- Each person edits their own folders; message before touching the other's files.
- Never commit `.env`, raw data, or model weights.
