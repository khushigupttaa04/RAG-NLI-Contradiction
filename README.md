# RAG + NLI Contradiction Detection for Social Media Statements

B.Tech Major Project · AIML · UPES Dehradun
**Team:** Khushi Gupta, Priya Mehta · **Mentor:** Dr. Saurabh Shanu

Detects when a public figure's new post contradicts something they said earlier.
For each new post, the system **retrieves** that person's earlier statements on the same
topic (RAG) and **classifies** each pair as agreement, neutral or contradiction with a
confidence score (NLI). Flagged pairs are shown side by side for a human to judge.

## Status

| Phase | Weeks | Status |
|---|---|---|
| 1. Ingestion pipeline | 1–4 | ✅ Done: replay → n8n → FastAPI → Postgres, tested and duplicate-safe |
| 2a. Data | 5 | ✅ 358,636 cleaned statements, 24 profiles, 2017–2022 |
| 2b. Retrieval (RAG) | 5–8 | 🟡 2020 data indexed in Qdrant; earlier-only filtering in progress |
| 2c. NLI model | 5–8 | ✅ Own model: MNLI 85.7%, then hard negatives cut false contradictions 35% → 2% |
| 2d. Feasibility study | 5 | ✅ Done: see [findings](#key-findings) |
| 3. Dashboard | 9–11 | ⬜ |
| 4. Evaluation + packaging | 12–13 | ⬜ |

## Architecture

```
statements CSV ─► replay.py ─► n8n (Webhook → If → HTTP) ─► FastAPI /ingest ─► PostgreSQL
                                                                 │
                                    Qdrant (embeddings) ◄────────┤  retrieve(): same person,
                                                                 │  earlier posts, top-k
                                    NLI model (DeBERTa) ◄────────┤  /check (week 8)
                                    React dashboard ◄────────────┘  (weeks 9–11)
```

| Service | Port (host → container) | Role |
|---|---|---|
| PostgreSQL 16 | 5433 → 5432 | Statements (source of truth, no duplicates) |
| Qdrant | 6333 | Vector search filtered by person and date |
| n8n | 5678 | Ingestion workflow |
| FastAPI | 8000 | `/health`, `/ingest` (later `/check`) |

**Why this design**

| Choice | Reason |
|---|---|
| Retrieval before NLI | A person has thousands of posts; retrieval narrows each new post to a few earlier ones on the same topic |
| NLI for the decision | Embeddings find the topic but can't tell agreement from contradiction |
| Our own fine-tuned NLI | Pretrained NLI gives confident false alarms on tweets (see findings) |
| n8n + webhooks | Keeps ingestion separate from ML code; new sources need no code changes |
| Replay of a public archive | Live X/Twitter access is paid and restricted; replay behaves like a live feed |
| Docker Compose | One command starts everything on any machine |
| Human in the loop | Sarcasm, quotes and changed facts fool models; the system flags, a person decides |

## Data

**Source:** [Congress Tweets](https://github.com/alexlitel/congresstweets), June 2017 – Dec 2022
(2,009 of 2,020 days; 11 days missing from the source archive).
**Profiles:** 24 members of Congress, balanced by party (12 R, 11 D, 1 I) and chamber
(11 Senate, 13 House), all in office 2019–2021.

| Cleaning step | 2017–2022 | 2020 only |
|---|---|---|
| Raw tweets | 4,674,993 | 1,018,281 |
| 24 selected members | 530,960 | 134,538 |
| Retweets removed | 385,260 | 96,124 |
| Short replies removed | 379,984 | 94,708 |
| Under 5 words removed | **358,636** | **88,074** |

Rules: drop retweets; keep only the author's words in quote tweets; remove URLs (incl.
malformed); unescape HTML; drop short replies and posts under 5 words; timestamps in UTC.
Record format: `source_id, profile_id, platform, posted_at, text`.

`statements_2017_2022.csv` (83 MB) is **not in git**. Rebuild it with:
```bash
python scripts/download.py --start 2017-06-21 --end 2022-12-31
python scripts/clean.py --start-year 2017 --end-year 2022
```

## Key findings

**1. Real self-contradictions are rare.** A pretrained NLI model on retrieved pairs from
two prolific profiles gave **0 real contradictions in 120 top flags**, across raw 2020
tweets, filtered tweets, and 2017–2022 pairs ≥ 180 days apart
([details](data/processed/feasibility/README.md)). A claim filter cut flags by 57%.

**2. NLI confuses "different event" with "contradiction".** MNLI assumes both sentences
describe the same event, so "on show A at 8 PM" vs "on show B at 9 PM", two different
court rulings, or changed facts are labelled contradiction, often with ~1.0 confidence.

**3. Our own model inherits this, and hard negatives fix it.** DeBERTa-v3-small fine-tuned on
100k MNLI pairs reaches **85.7%** on MNLI but calls 35% of neutral tweet pairs contradictions.
Fine-tuning on 2,866 hard negatives from our own data cuts this to **2.0%** on unseen profiles,
while still catching **100%** of 50 test contradictions ([details](nli/README.md)).

**Evaluation plan (pending mentor approval):** injected contradictions with known answers
(precision/recall), false-alarm rate on real tweets, and hand-collected PolitiFact
Flip-O-Meter cases.

## Repository structure

```
api/                     FastAPI service (main.py, Dockerfile, requirements.txt)
n8n/                     Exported n8n workflow (import into local n8n)
scripts/                 download, eda, build_profiles, clean, replay
rag/                     Embeddings, Qdrant indexing, retrieval         (Priya)
nli/                     NLI training notebooks and results             (Khushi)
shared/                  Data contract between rag/ and nli/
data/processed/          profiles.csv, statements_2020.csv, feasibility/, flipometer_manual.csv
data/raw/                Raw tweets (git-ignored)
```

## Quick start

```bash
git clone https://github.com/khushigupttaa04/RAG-NLI-Contradiction.git
cd RAG-NLI-Contradiction
python -m venv venv && source venv/Scripts/activate      # Windows Git Bash
pip install -r requirements.txt
cp .env.example .env
docker compose up -d --build
curl http://localhost:8000/health                        # {"status":"ok"}
```
Open http://localhost:5678, import `n8n/ingest_workflow.json`, click **Publish**, then:
```bash
python scripts/replay.py --limit 5
```

## Working together

- `git pull --rebase origin main` before every session; commit before pulling.
- Each person edits their own folders; message before touching the other's.
- Never commit `.env`, raw data, large CSVs, or model weights.
