#!/usr/bin/env python3
"""Male CLI pro REST API brany (digest auth admin/admin, s opakovanim pri slabe WiFi).

  python -I -X utf8 tools\\gw.py HOST get sensor "Doba běhu"
  python -I -X utf8 tools\\gw.py HOST post switch "Povolit zápis" turn_on
  python -I -X utf8 tools\\gw.py HOST set number "Číslo zařízení (po restartu)" 1
  python -I -X utf8 tools\\gw.py HOST press button "Restart brány"
  python -I -X utf8 tools\\gw.py HOST ota firmware\\grundig-ota.bin
"""

import os
import sys
import time
from urllib.parse import quote

import requests
from requests.auth import HTTPDigestAuth

AUTH = HTTPDigestAuth(os.environ.get("GW_USER", "admin"), os.environ.get("GW_PASSWORD", "admin"))


def req(method, url, **kw):
    last = None
    for _ in range(4):
        try:
            return requests.request(method, url, auth=AUTH, timeout=kw.pop("timeout", 10), **kw)
        except requests.RequestException as e:
            last = e
            time.sleep(1.5)
    raise SystemExit(f"nedostupne: {url} ({type(last).__name__})")


def main(argv):
    host, cmd = argv[0], argv[1]
    base = f"http://{host}"
    if cmd == "get":
        r = req("GET", f"{base}/{argv[2]}/{quote(argv[3])}")
        print(r.status_code, r.text)
    elif cmd == "post":
        r = req("POST", f"{base}/{argv[2]}/{quote(argv[3])}/{argv[4]}")
        print(r.status_code)
    elif cmd == "set":
        key = "option" if argv[2] == "select" else "value"
        r = req("POST", f"{base}/{argv[2]}/{quote(argv[3])}/set", params={key: argv[4]})
        print(r.status_code)
    elif cmd == "press":
        r = req("POST", f"{base}/{argv[2]}/{quote(argv[3])}/press")
        print(r.status_code)
    elif cmd == "ota":
        with open(argv[2], "rb") as f:
            r = req("POST", f"{base}/update", files={"update": (os.path.basename(argv[2]), f, "application/octet-stream")}, timeout=180)
        print(r.status_code, r.text.strip()[:80])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
