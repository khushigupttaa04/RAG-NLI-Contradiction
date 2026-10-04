# rag/ — Retrieval (owner: Priya)

Turns statements into embeddings, stores them in Qdrant, and finds a profile's
most similar **earlier** statements for a new post.

- Embedding model: `sentence-transformers/all-MiniLM-L6-v2` (384 dims, cosine)
- Qdrant collection: `statements`; point id = `statements.id` in Postgres
- Payload: `profile_id`, `posted_at` (Unix timestamp), `source_id`, `text`
- Main function: `retrieve(profile_id, text, posted_at, k=5)` — see `shared/schema.py`
