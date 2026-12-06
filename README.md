# Contradiction Detection in Social Media Statements using RAG and NLI

Flags when a public profile's new statement contradicts something they said earlier.
A new post is checked for whether it makes a claim, then compared against the profile's
most similar past claims (retrieval, Qdrant) using a fine-tuned NLI model (DeBERTa-style
cross-encoder). Pairs scored above the contradiction threshold (0.9) become flags you can
review in the dashboard.

## Architecture

| Service   | Port | What it does |
|-----------|------|--------------|
| postgres  | 5433 | statements, profiles, flags |
| qdrant    | 6333 | claim embeddings per profile |
| n8n       | 5678 | ingestion workflow (`n8n/`) |
| api       | 8000 | FastAPI: `/ingest`, `/check`, `/flags`, `/profiles` |
| dashboard | 3000 | React review UI (nginx, proxies to the api) |

## 1. Prerequisites

- Docker Desktop (with Compose)
- Python 3.12 + a virtual environment (for the loading and evaluation scripts)
- About 6 GB of free disk space for the model, data and Qdrant index

## 2. Setup

```bash
git clone <repo-url> && cd <repo>
cp .env.example .env            # fill in the passwords
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r api/requirements.txt
```

## 3. Get the NLI model (Kaggle)

The fine-tuned weights are not in git. Open the Kaggle notebook
[hard-negatives-mnli](https://www.kaggle.com/code/khushigupttaa09/hard-negatives-mnli),
download `nli-hn-model.zip` (about 462 MB) from its **Output** tab, and unzip it so the folder looks like this:

```
models/nli-hn-model/
  config.json
  model.safetensors
  tokenizer.json (and other tokenizer files)
```

Check it with `python nli/classify.py`: it should load the model and print a label for each sample pair.

## 4. Start everything

```bash
docker compose up --build -d
```

- API docs: http://localhost:8000/docs
- Dashboard: http://localhost:3000
- n8n: http://localhost:5678 (import `n8n/ingest_workflow.json` on first run)

## 5. Load data and build the index (first run only)

```bash
set -a; source .env; set +a     # load DB settings into the shell
python scripts/bulk_load.py --file <statements.csv>   # ~358k statements -> Postgres
python scripts/load_profiles.py                       # 24 profiles
python rag/embed_and_index.py                         # claims -> Qdrant (~303k points)
```

New statements sent to `/ingest` (for example by n8n) are indexed automatically.

## 6. Use it

```bash
curl -X POST localhost:8000/check -H "Content-Type: application/json" \
  -d '{"profile_id":"bernie_sanders","source_id":"demo-1","text":"...","posted_at":"2026-01-01T00:00:00Z"}'
```

Flags then appear in the dashboard, where you can **Confirm** or **Dismiss** each one.

## 7. Evaluation scripts

| Script | Purpose |
|--------|---------|
| `nli/choose_threshold.py` | false-alarm vs recall at each threshold on the hard-negative test set |
| `scripts/eval_injected.py --cleanup` | end-to-end recall on hand-written injected contradictions |
| `scripts/eval_baseline.py` | same test against random earlier posts (no-retrieval baseline) and the true earlier tweet (oracle), at thresholds 0.5 / 0.7 / 0.9 |
| `scripts/adjudicate.py list/merge` | resolve labelling disagreements into `label_pairs_gold.csv` |

## Key results

| Metric | Value |
|--------|-------|
| False contradictions on hard negatives | 35.0% → 2.0% (after hard-negative fine-tuning) |
| Contradiction recall | 100% |
| MNLI accuracy | 84.5% |
| False alarm rate at threshold 0.9 | 0.68% |
| Inter-annotator agreement | κ = 0.756 |
| Injected test, end-to-end recall at 0.9 | 8.3% (18.3% at 0.7); random-retrieval baseline 0% |
| False alarms on consistent controls | 1.7% |

## Repo layout

```
api/        FastAPI app (ingest, check, flags)
rag/        embedding, Qdrant store, profile routes
nli/        classifier + threshold selection
dashboard/  React + Vite review UI
n8n/        exported ingestion workflow
scripts/    loading, evaluation, adjudication
models/     NLI weights (git-ignored)
data/       raw + processed data (git-ignored)
```

## Authors

Khushi · Priya Mehta. Mentor: Dr. Saurabh Shanu, UPES.
