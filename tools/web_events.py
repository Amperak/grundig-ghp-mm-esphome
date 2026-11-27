#!/usr/bin/env python3
"""Cte stream udalosti (/events) z weboveho serveru brany: stavy entit a logy.

Pouziti:
  .venv\\Scripts\\python -I tools\\web_events.py --host grundig.local --seconds 30
Uzivatel/heslo webu: --user/--password (vychozi admin/admin).
"""

import argparse
import json
import sys
import time

import requests
from requests.auth import HTTPDigestAuth


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="grundig.local")
    ap.add_argument("--user", default="admin")
    ap.add_argument("--password", default="admin")
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--states-only", action="store_true")
    args = ap.parse_args()

    url = f"http://{args.host}/events"
    end = time.time() + args.seconds
    with requests.get(url, auth=HTTPDigestAuth(args.user, args.password), stream=True, timeout=10) as r:
        if r.status_code != 200:
            print(f"HTTP {r.status_code}", file=sys.stderr)
            return 1
        r.encoding = "utf-8"  # SSE je vzdy UTF-8, requests by jinak hadal latin-1
        event = None
        for raw in r.iter_lines(decode_unicode=True):
            if time.time() > end:
                break
            if raw is None:
                continue
            line = raw.strip()
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data = line[5:].strip()
                if event == "state":
                    try:
                        d = json.loads(data)
                        print(f"STATE {d.get('name') or d.get('id')}: {d.get('state', d.get('value'))}", flush=True)
                    except json.JSONDecodeError:
                        print("STATE", data, flush=True)
                elif event == "log" and not args.states_only:
                    print("LOG", data, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
