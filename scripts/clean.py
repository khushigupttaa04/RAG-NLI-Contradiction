"""Clean Congress Tweets for the selected profiles.

Usage:
    python scripts/clean.py                       # 2020 only -> statements_2020.csv
    python scripts/clean.py --start-year 2017 --end-year 2022
                                                  # -> statements_2017_2022.csv
Loads files one day at a time and keeps only selected members,
so memory stays low even for many years.
"""
import argparse
import glob
import html
import json
import os
import re

import pandas as pd

SELECTED = [
    # Republicans
    "Ted Cruz", "John Cornyn", "Marco Rubio", "Marsha Blackburn",
    "Mitch McConnell", "Joni Ernst", "Chip Roy", "Tim Burchett",
    "Andy Biggs", "Don Bacon", "Matt Gaetz", "Elise Stefanik",
    # Democrats + Independent
    "Elizabeth Warren", "Ed Markey", "Dick Durbin", "Bernie Sanders",
    "Patty Murray", "Pramila Jayapal", "Bill Pascrell", "Ted Lieu",
    "Ro Khanna", "Alexandria Ocasio-Cortez", "Josh Gottheimer", "Ilhan Omar",
]

URL_RE = re.compile(r"https?:/+\S+")
SPACE_RE = re.compile(r"\s+")
DAY_FILE = re.compile(r"^(\d{4})-\d{2}-\d{2}\.json$")


def clean_text(text: str) -> str:
    """Clean a single tweet. Reused later by the /ingest API."""
    if not isinstance(text, str):
        return ""
    text = text.split(" QT @")[0]        # keep only the author's own words
    text = URL_RE.sub("", text)           # remove links (incl. malformed https:/)
    text = html.unescape(text)            # &amp; -> &
    text = SPACE_RE.sub(" ", text).strip()
    return text


def word_count(text: str) -> int:
    return len(text.split())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start-year", type=int, default=2020)
    ap.add_argument("--end-year", type=int, default=2020)
    args = ap.parse_args()
    y0, y1 = args.start_year, args.end_year

    # Selected members and their account ids
    profiles = pd.read_csv("data/processed/profiles.csv", dtype={"user_id": str})
    missing = set(SELECTED) - set(profiles["name"])
    if missing:
        print("WARNING - names not found in profiles.csv:", missing)
    profiles = profiles[profiles["name"].isin(SELECTED)]
    ids = set(profiles["user_id"])

    # 1. Load day files, keeping only selected members' tweets
    raw_total, rows, files = 0, [], 0
    for f in sorted(glob.glob("data/raw/*.json")):
        m = DAY_FILE.match(os.path.basename(f))
        if not m or not (y0 <= int(m.group(1)) <= y1):
            continue
        with open(f, encoding="utf-8") as fh:
            day = json.load(fh)
        files += 1
        raw_total += len(day)
        rows.extend(t for t in day if str(t.get("user_id")) in ids)
    if not files:
        raise SystemExit(f"No day files found for {y0}-{y1} in data/raw/")

    funnel = [(f"Raw tweets ({y0}-{y1}, {files} days)", raw_total)]

    df = pd.DataFrame(rows)
    df["id"] = df["id"].astype(str)
    df["user_id"] = df["user_id"].astype(str)
    df = df.drop_duplicates(subset="id")
    df = df.merge(profiles[["user_id", "profile_id", "name", "party", "chamber"]],
                  on="user_id", how="inner")
    funnel.append(("Selected members only", len(df)))

    # 2. Drop retweets
    df = df[~df["text"].str.startswith("RT @", na=False)]
    funnel.append(("After removing retweets", len(df)))

    # 3. Clean text
    df["clean"] = df["text"].apply(clean_text)

    # 4. Drop short replies
    short_reply = df["clean"].str.startswith("@") & (df["clean"].apply(word_count) < 8)
    df = df[~short_reply]
    funnel.append(("After removing short replies", len(df)))

    # 5. Drop very short / empty
    df = df[df["clean"].apply(word_count) >= 5]
    funnel.append(("After removing < 5 words", len(df)))

    # 6. UTC timestamps, sorted
    df["posted_at"] = pd.to_datetime(df["time"], utc=True)
    df = df.sort_values("posted_at")
    df["posted_at"] = df["posted_at"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    out = pd.DataFrame({
        "source_id": df["id"],
        "profile_id": df["profile_id"],
        "platform": "x",
        "posted_at": df["posted_at"],
        "text": df["clean"],
    })
    name = f"statements_{y0}.csv" if y0 == y1 else f"statements_{y0}_{y1}.csv"
    path = f"data/processed/{name}"
    out.to_csv(path, index=False, encoding="utf-8")

    print("\nCleaning funnel:")
    for step, n in funnel:
        print(f"  {step:<36} {n:>10,}")
    print(f"\nFinal: {len(out):,} statements from {out['profile_id'].nunique()} profiles -> {path}")
    print("\nPer year:")
    print(out["posted_at"].str[:4].value_counts().sort_index().to_string())
    print("\nPer profile:")
    print(out["profile_id"].value_counts().to_string())


if __name__ == "__main__":
    main()
