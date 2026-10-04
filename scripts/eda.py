import glob
import pandas as pd

files = sorted(glob.glob("data/raw/2020-*.json"))
df = pd.concat([pd.read_json(f) for f in files], ignore_index=True)

print("Total tweets:", len(df))
print("Accounts:", df["screen_name"].nunique())
print("Retweets:", df["text"].str.startswith("RT @").sum())
print("\nTop 15 accounts:")
print(df["screen_name"].value_counts().head(15))

import json
users = json.load(open("data/raw/historical-users-filtered.json", encoding="utf-8"))
print(type(users), len(users))
print(json.dumps(users[0], indent=2))
profiles = pd.read_csv("data/processed/profiles.csv", dtype={"user_id": str})
df["user_id"] = df["user_id"].astype(str)
orig = df[~df["text"].str.startswith("RT @")]
merged = orig.merge(profiles, on="user_id")
print(merged.groupby(["name", "party", "chamber"]).size()
            .sort_values(ascending=False).head(40))