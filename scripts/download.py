import os, time, requests
from datetime import date, timedelta

BASE = "https://raw.githubusercontent.com/alexlitel/congresstweets/master/data/{}.json"
OUT = "data/raw"

start = date(2020, 1, 1)
end = date(2020, 12, 31)

os.makedirs(OUT, exist_ok=True)
d = start
while d <= end:
    path = f"{OUT}/{d}.json"
    if not os.path.exists(path):            # skip files already downloaded
        r = requests.get(BASE.format(d))
        if r.status_code == 200:
            open(path, "wb").write(r.content)
            print("ok  ", d)
        else:
            print("miss", d, r.status_code)
        time.sleep(0.5)                     # be polite to GitHub
    d += timedelta(days=1)
