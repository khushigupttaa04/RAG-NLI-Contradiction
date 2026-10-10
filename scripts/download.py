"""Download Congress Tweets daily files.

Usage:
    python scripts/download.py --start 2017-06-21 --end 2022-12-31
Files that already exist are skipped, so it is safe to re-run.
"""
import argparse
import os
import time
from datetime import date, timedelta

import requests

BASE = "https://raw.githubusercontent.com/alexlitel/congresstweets/master/data/{}.json"
OUT = "data/raw"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--start", default="2017-06-21")
    p.add_argument("--end", default="2022-12-31")
    p.add_argument("--delay", type=float, default=0.3)
    args = p.parse_args()

    start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)
    os.makedirs(OUT, exist_ok=True)
    session = requests.Session()

    ok = skipped = missed = 0
    d = start
    while d <= end:
        path = f"{OUT}/{d}.json"
        if os.path.exists(path):
            skipped += 1
        else:
            try:
                r = session.get(BASE.format(d), timeout=30)
                if r.status_code == 200:
                    with open(path, "wb") as f:
                        f.write(r.content)
                    ok += 1
                    print("ok  ", d)
                else:
                    missed += 1
                    print("miss", d, r.status_code)
            except requests.RequestException as e:
                missed += 1
                print("err ", d, e)
            time.sleep(args.delay)
        d += timedelta(days=1)

    print(f"\nDownloaded {ok}, already had {skipped}, missing {missed}")


if __name__ == "__main__":
    main()
