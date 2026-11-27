#!/usr/bin/env python3
"""Prubezny zaznam vsech hodnot brany do CSV (z proudu udalosti /events).

Kazda zmena stavu libovolne entity = jeden radek:
  cas (ISO), entita (napr. sensor/Venkovní teplota), hodnota (value), stav (text)
Zmeny surovych registru z logu brany (log_reg_changes, tag ghp_reg) se ukladaji
jako entita reg/<adresa>, hodnota = nova hodnota, stav = puvodni hodnota.
Pri vypadku spojeni se samo znovu pripoji. Ukonceni Ctrl+C.

  .venv\\Scripts\\python -I -X utf8 tools\\record.py --host grundig.local --out logs\\zaznam.csv
"""

import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import datetime

import requests
from requests.auth import HTTPDigestAuth


REG_RE = re.compile(r"\[ghp_reg[^\]]*\]: R (\d+)=(-?\d+) \((?:bylo (-?\d+)|prvni)\)")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="grundig.local")
    ap.add_argument("--user", default="admin")
    ap.add_argument("--password", default="admin")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    out = args.out or os.path.join("logs", f"zaznam-{datetime.now():%Y-%m-%d_%H-%M}.csv")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    new = not os.path.exists(out)
    f = open(out, "a", newline="", encoding="utf-8-sig")
    w = csv.writer(f, delimiter=";")
    if new:
        w.writerow(["cas", "entita", "hodnota", "stav"])
    print(f"Zaznam do {out}", flush=True)

    auth = HTTPDigestAuth(args.user, args.password)
    rows = 0
    while True:
        try:
            with requests.get(f"http://{args.host}/events", auth=auth, stream=True, timeout=(10, 120)) as r:
                if r.status_code != 200:
                    raise RuntimeError(f"HTTP {r.status_code}")
                r.encoding = "utf-8"
                print(f"{datetime.now():%H:%M:%S} pripojeno", flush=True)
                event = None
                for raw in r.iter_lines(decode_unicode=True):
                    line = (raw or "").strip()
                    if line.startswith("event:"):
                        event = line[6:].strip()
                    elif line.startswith("data:") and event == "log":
                        m = REG_RE.search(ANSI_RE.sub("", line))
                        if m:
                            w.writerow([
                                datetime.now().isoformat(timespec="seconds"),
                                f"reg/{m.group(1)}",
                                m.group(2),
                                m.group(3) if m.group(3) is not None else "prvni",
                            ])
                            rows += 1
                    elif line.startswith("data:") and event == "state":
                        try:
                            d = json.loads(line[5:].strip())
                        except json.JSONDecodeError:
                            continue
                        w.writerow([
                            datetime.now().isoformat(timespec="seconds"),
                            d.get("id") or d.get("name"),
                            d.get("value", ""),
                            d.get("state", ""),
                        ])
                        rows += 1
                        if rows % 20 == 0:
                            f.flush()
        except KeyboardInterrupt:
            break
        except Exception as e:  # vypadek WiFi, restart brany...
            f.flush()
            print(f"{datetime.now():%H:%M:%S} spojeni preruseno ({type(e).__name__}), znovu za 10 s", flush=True)
            time.sleep(10)
    f.close()
    print(f"Konec, zapsano {rows} radku")
    return 0


if __name__ == "__main__":
    sys.exit(main())
