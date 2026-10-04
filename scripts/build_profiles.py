import json, re
import pandas as pd

users = json.load(open("data/raw/historical-users-filtered.json", encoding="utf-8"))

rows = []
for u in users:
    if u["type"] != "member":
        continue
    pid = re.sub(r"[^a-z0-9]+", "_", u["name"].lower()).strip("_")
    for acc in u["accounts"]:
        rows.append({
            "user_id": str(acc["id"]),
            "screen_name": acc["screen_name"],
            "account_type": acc["account_type"],
            "profile_id": pid,
            "name": u["name"],
            "party": u.get("party"),
            "chamber": u.get("chamber"),
        })

profiles = pd.DataFrame(rows)
profiles.to_csv("data/processed/profiles.csv", index=False)
print(len(profiles), "accounts →", profiles["profile_id"].nunique(), "members")
