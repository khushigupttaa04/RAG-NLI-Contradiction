import glob
import html
import json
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

URL_RE = re.compile(r"https?://\S+")
SPACE_RE = re.compile(r"\s+")


def clean_text(text: str) -> str:
    """Clean a single tweet. Reused later by the /ingest API."""
    if not isinstance(text, str):
        return ""
    text = text.split(" QT @")[0]        # keep only the author's own words
    text = URL_RE.sub("", text)           # remove links
    text = html.unescape(text)            # &amp; -> &
    text = SPACE_RE.sub(" ", text).strip()
    return text


def word_count(text: str) -> int:
    return len(text.split())


def main():
    funnel = []

    # 1. Load raw tweets (json.load keeps ids as exact strings)
    rows = []
    for f in sorted(glob.glob("data/raw/2020-*.json")):
        with open(f, encoding="utf-8") as fh:
            rows.extend(json.load(fh))
    df = pd.DataFrame(rows)
    df["id"] = df["id"].astype(str)
    df["user_id"] = df["user_id"].astype(str)
    df = df.drop_duplicates(subset="id")
    funnel.append(("Raw tweets (2020)", len(df)))

    # 2. Keep only the selected members
    profiles = pd.read_csv("data/processed/profiles.csv", dtype={"user_id": str})
    missing = set(SELECTED) - set(profiles["name"])
    if missing:
        print("WARNING - names not found in profiles.csv:", missing)
    profiles = profiles[profiles["name"].isin(SELECTED)]
    df = df.merge(profiles[["user_id", "profile_id", "name", "party", "chamber"]],
                  on="user_id", how="inner")
    funnel.append(("Selected members only", len(df)))

    # 3. Drop retweets
    df = df[~df["text"].str.startswith("RT @", na=False)]
    funnel.append(("After removing retweets", len(df)))

    # 4-6. Clean text
    df["clean"] = df["text"].apply(clean_text)

    # 7. Drop short replies
    is_short_reply = df["clean"].str.startswith("@") & (df["clean"].apply(word_count) < 8)
    df = df[~is_short_reply]
    funnel.append(("After removing short replies", len(df)))

    # 8. Drop very short / empty tweets
    df = df[df["clean"].apply(word_count) >= 5]
    funnel.append(("After removing < 5 words", len(df)))

    # 9. Timestamps to UTC ISO format
    df["posted_at"] = pd.to_datetime(df["time"], utc=True)
    df = df.sort_values("posted_at")
    df["posted_at"] = df["posted_at"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    # 10. Final format
    out = pd.DataFrame({
        "source_id": df["id"],
        "profile_id": df["profile_id"],
        "platform": "x",
        "posted_at": df["posted_at"],
        "text": df["clean"],
    })
    out.to_csv("data/processed/statements_2020.csv", index=False, encoding="utf-8")

    # Report
    print("\nCleaning funnel:")
    for step, n in funnel:
        print(f"  {step:<32} {n:>9,}")
    print(f"\nFinal: {len(out):,} statements from {out['profile_id'].nunique()} profiles")
    print("\nPer profile:")
    print(out["profile_id"].value_counts().to_string())
    print("\nSample rows:")
    print(out.sample(5, random_state=42).to_string(index=False))


if __name__ == "__main__":
    main()