#!/usr/bin/env python3
"""Test brany od konce do konce: simulator sbernice + ovladani pres web.

Seriovy port se otevre jen jednou (nektere klony CH340 s novym ovladacem
WCH pri opakovanem otevreni hlasi chybu 31).

1. pusti simulator (tools/bus_sim.py) ve vlakne,
2. overi, ze ESP prijima ramce a ukazuje hodnoty,
3. zapne "Povolit zápis", nastavi TUV a rezim,
4. overi, ze simulator dostal zapisy 0x06 a ze je ESP potvrdilo.

  .venv\\Scripts\\python -I -X utf8 tools\\e2e_test.py --port COM8 --host 192.168.2.155
"""

import argparse
import os
import sys
import threading
import time
from urllib.parse import quote

import requests
from requests.auth import HTTPDigestAuth

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bus_sim import Sim  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--host", default="grundig.local")
    ap.add_argument("--user", default="admin")
    ap.add_argument("--password", default="admin")
    ap.add_argument("--tuv", type=int, default=50)
    ap.add_argument("--mode", default="Topení + TUV")
    args = ap.parse_args()

    auth = HTTPDigestAuth(args.user, args.password)
    base = f"http://{args.host}"

    def http(method, path, **kw):
        for attempt in range(4):  # slaby WiFi signal -> par pokusu
            try:
                r = requests.request(method, base + path, auth=auth, timeout=8, **kw)
                return r
            except requests.RequestException as e:
                print(f"  HTTP pokus {attempt + 1} selhal: {type(e).__name__}")
                time.sleep(1)
        raise SystemExit(f"ESP nedostupne: {path}")

    def state(domain, name):
        r = http("GET", f"/{domain}/{quote(name)}")
        return r.json() if r.status_code == 200 else {"error": r.status_code}

    sim = Sim(args.port, verbose=False)
    stop = threading.Event()

    def run():
        while not stop.is_set():
            t0 = time.time()
            sim.cycle()
            time.sleep(max(0.0, 1.0 - (time.time() - t0)))

    th = threading.Thread(target=run, daemon=True)
    th.start()
    ok = True
    try:
        print("== prijem (10 s)")
        f0 = state("sensor", "Platné rámce").get("value")
        time.sleep(10)
        f1 = state("sensor", "Platné rámce").get("value")
        print(f"  platne ramce {f0} -> {f1}")
        print("  komunikace:", state("binary_sensor", "Komunikace s jednotkou").get("state"))
        print("  venkovni teplota:", state("sensor", "Venkovní teplota").get("state"))
        print("  rezim:", state("select", "Režim").get("state"))
        print("  TUV:", state("number", "Žádaná teplota TUV").get("state"))
        if not (isinstance(f0, (int, float)) and isinstance(f1, (int, float)) and f1 > f0):
            print("  CHYBA: ramce nepribyvaji")
            ok = False

        print("== zapis")
        print("  povolit zapis:", http("POST", f"/switch/{quote('Povolit zápis')}/turn_on").status_code)
        print("  TUV:", http("POST", f"/number/{quote('Žádaná teplota TUV')}/set", params={"value": str(args.tuv)}).status_code)
        print("  rezim:", http("POST", f"/select/{quote('Režim')}/set", params={"option": args.mode}).status_code)
        time.sleep(12)
        print("  simulator prijal zapisy:", sim.writes_seen)
        print("  stav ovladace v simulatoru:", sim.ctrl)
        for name in ("Zápisy odeslané", "Zápisy potvrzené", "Zápisy nepotvrzené", "Zápisy ve frontě"):
            print(f"  {name}: {state('sensor', name).get('value')}")
        print("  rezim na webu:", state("select", "Režim").get("state"))
        print("  TUV na webu:", state("number", "Žádaná teplota TUV").get("state"))
        if sim.ctrl[5] != args.tuv:
            print("  CHYBA: zapis TUV nedorazil")
            ok = False
    finally:
        print("  vypnout zapis:", http("POST", f"/switch/{quote('Povolit zápis')}/turn_off").status_code)
        stop.set()
        th.join(timeout=3)
        sim.ser.close()
    print("VYSLEDEK:", "OK" if ok else "CHYBA", f"(chybnych prijmu v simulatoru: {sim.bad_rx})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
