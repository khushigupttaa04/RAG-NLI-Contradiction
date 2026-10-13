"""
Bulk-load a cleaned statements CSV straight into Postgres (skips n8n).
Duplicates are skipped (ON CONFLICT DO NOTHING), so it is safe to re-run.

    python scripts/bulk_load.py --file data/processed/<the 2017-2022 csv>

CSV columns needed: source_id, profile_id, platform, posted_at, text
"""

import argparse
import os

import pandas as pd
import psycopg2
from dotenv import load_dotenv
from psycopg2.extras import execute_values

load_dotenv()
ap = argparse.ArgumentParser()
ap.add_argument("--file", required=True)
args = ap.parse_args()

conn = psycopg2.connect(
    host="localhost",
    port=5433,
    dbname="statementguard",
    user="sg_user",
    password=os.environ.get("POSTGRES_PASSWORD", "sg_user"),
)
cur = conn.cursor()


def count():
    cur.execute("SELECT count(*) FROM statements;")
    return cur.fetchone()[0]


before = count()
cols = ["source_id", "profile_id", "platform", "posted_at", "text"]

for chunk in pd.read_csv(args.file, dtype={"source_id": str}, chunksize=5000):
    rows = list(chunk[cols].itertuples(index=False, name=None))
    execute_values(
        cur,
        "INSERT INTO statements (source_id, profile_id, platform, posted_at, text) "
        "VALUES %s ON CONFLICT (source_id) DO NOTHING",
        rows,
    )
    conn.commit()
    print("loaded chunk of", len(rows))

after = count()
print(f"Rows before: {before}  after: {after}  new: {after - before}")
cur.close()
conn.close()
