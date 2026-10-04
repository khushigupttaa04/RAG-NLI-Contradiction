import argparse
import json
import time

import pandas as pd
import requests

DEFAULT_URL = "http://localhost:5678/webhook/ingest"


def main():
    p = argparse.ArgumentParser(description="Replay statements to the n8n webhook")
    p.add_argument("--file", default="data/processed/statements_2020.csv")
    p.add_argument("--url", default=DEFAULT_URL)
    p.add_argument("--limit", type=int, default=None, help="send only N rows")
    p.add_argument("--delay", type=float, default=0.5, help="seconds between rows")
    p.add_argument("--profile", default=None, help="only this profile_id")
    p.add_argument("--dry-run", action="store_true", help="print instead of sending")
    args = p.parse_args()

    df = pd.read_csv(args.file, dtype={"source_id": str})
    df = df.sort_values("posted_at")
    if args.profile:
        df = df[df["profile_id"] == args.profile]
    if args.limit:
        df = df.head(args.limit)

    sent, failed = 0, []
    for row in df.to_dict(orient="records"):
        if args.dry_run:
            print(json.dumps(row, ensure_ascii=False))
            sent += 1
            continue
        try:
            r = requests.post(args.url, json=row, timeout=10)
            r.raise_for_status()
            sent += 1
            print(f"ok   {row['source_id']} {row['profile_id']} -> {r.json().get('status')}")
        except requests.RequestException as e:
            failed.append({"source_id": row["source_id"], "error": str(e)})
            print(f"FAIL {row['source_id']}: {e}")
        time.sleep(args.delay)

    print(f"\nSent: {sent}  Failed: {len(failed)}")
    if failed:
        with open("data/processed/replay_failures.json", "w") as f:
            json.dump(failed, f, indent=2)
        print("Failures saved to data/processed/replay_failures.json")


if __name__ == "__main__":
    main()
