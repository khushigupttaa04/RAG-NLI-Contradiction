"""Pick real earlier tweets for the injected-contradiction test and write a template CSV.

Run from the project root (venv active, Docker up):
    python scripts/make_injected.py
Output: data/processed/injected_template.csv  (fill in contra_text and consistent_text)
"""

import csv
import os
import random
import re
import sys
from datetime import timedelta
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from shared.claim_filter import is_claim  # noqa: E402

load_dotenv()
N_CASES = 90
OUT = Path("data/processed/injected_template.csv")
TYPES = ["direct", "partial", "hedged", "numeric"]
URL_RE = re.compile(r"https?:/+\S+")
LAST_DAY = "2022-12-31"

conn = psycopg2.connect(host="localhost", port=5433, dbname=os.getenv("POSTGRES_DB", "statementguard"),
                        user=os.getenv("POSTGRES_USER", "sg_user"),
                        password=os.getenv("POSTGRES_PASSWORD", "sg_user"))
cur = conn.cursor()
cur.execute("SELECT setseed(0.42)")  # same sample every run
cur.execute("SELECT profile_id FROM profiles ORDER BY profile_id")
profiles = [r[0] for r in cur.fetchall()]

# Candidate claims per profile: a full sentence or two, posted early enough to leave room for a later post
pool = {}
for pid in profiles:
    cur.execute("""
        SELECT source_id, posted_at, text FROM statements
        WHERE profile_id = %s AND length(text) BETWEEN 90 AND 280
          AND posted_at < '2022-06-01'
        ORDER BY random() LIMIT 60""", (pid,))
    rows = [r for r in cur.fetchall()
            if is_claim(r[2]) and not URL_RE.search(r[2]) and len(r[2].split()) >= 12]
    pool[pid] = rows
conn.close()

# Round-robin over profiles until we have N_CASES tweets
rng = random.Random(42)
cases, i = [], 0
while len(cases) < N_CASES:
    pid = profiles[i % len(profiles)]
    if pool[pid]:
        cases.append((pid, *pool[pid].pop(0)))
    i += 1

OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["case_id", "profile_id", "earlier_source_id", "earlier_posted_at", "earlier_text",
                "new_posted_at", "contra_type", "contra_text", "consistent_text", "writer"])
    for n, (pid, sid, posted, text) in enumerate(cases, 1):
        new_at = min(posted + timedelta(days=rng.randint(60, 365)),
                     posted.replace(year=2022, month=12, day=31))
        ctype = "numeric" if re.search(r"\d", text) and n % 4 == 0 else TYPES[n % 3]
        w.writerow([n, pid, sid, posted.isoformat(), text, new_at.isoformat(), ctype, "", "",
                    "Khushi" if n <= 45 else "Priya"])
print(f"Wrote {len(cases)} cases to {OUT}")