"""
Create/refresh the `profiles` table (name, party, chamber) for the profiles that have statements.
Safe to re-run.

    python scripts/load_profiles.py
"""

import os

import pandas as pd
import psycopg2
from dotenv import load_dotenv
from psycopg2.extras import execute_values

load_dotenv()

dsn = os.environ.get("DATABASE_URL")
conn = psycopg2.connect(dsn) if dsn else psycopg2.connect(
    host="localhost",
    port=5433,
    dbname="statementguard",
    user="sg_user",
    password=os.environ.get("POSTGRES_PASSWORD", "sg_user"),
)
cur = conn.cursor()

cur.execute(
    "CREATE TABLE IF NOT EXISTS profiles ("
    "profile_id TEXT PRIMARY KEY, name TEXT NOT NULL, party TEXT, chamber TEXT)"
)
cur.execute("SELECT DISTINCT profile_id FROM statements")
wanted = {r[0] for r in cur.fetchall()}

df = pd.read_csv("data/processed/profiles.csv", dtype=str, keep_default_na=False)
df = df[df["profile_id"].isin(wanted)].drop_duplicates("profile_id")
df = df[["profile_id", "name", "party", "chamber"]]

execute_values(
    cur,
    "INSERT INTO profiles (profile_id, name, party, chamber) VALUES %s "
    "ON CONFLICT (profile_id) DO UPDATE SET name = EXCLUDED.name, "
    "party = EXCLUDED.party, chamber = EXCLUDED.chamber",
    list(df.itertuples(index=False, name=None)),
)
conn.commit()
print(f"profiles table: {len(df)} rows (statements has {len(wanted)} distinct profile_ids)")
missing = wanted - set(df["profile_id"])
if missing:
    print("WARNING: no name/party/chamber found for:", sorted(missing))
cur.close()
conn.close()
