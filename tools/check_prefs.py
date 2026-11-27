#!/usr/bin/env python3
"""Kontrola, ze se ulozena nastaveni (globals s restore_value) vejdou do flash ESP8266.

ESPHome na ESP8266 ma pro ulozena nastaveni ve flash jen 128 slov (512 B).
Zaznamy se ukladaji za sebou: nejdriv globals (HARDWARE), pak pocitadlo
tovarniho resetu (2 slova), WiFi (26 slov) a klic API (9 slov). Kdyz se nevejdou,
ESPHome nic nehlasi a WiFi se proste neulozi.

  .venv\\Scripts\\python -I tools\\check_prefs.py ghp-mm10.yaml
"""

import sys

import yaml

FLASH_WORDS = 128
AFTER_GLOBALS = {"factory_reset": 2, "wifi (SavedWifiSettings 98 B)": 26, "api klic (32 B)": 9}
RESERVE = 16  # rezerva pro pripadne dalsi zaznamy ESPHome


class Loader(yaml.SafeLoader):
    pass


Loader.add_multi_constructor("!", lambda loader, suffix, node: None)


def words(nbytes: int) -> int:
    return (nbytes + 3) // 4 + 1  # data zaokrouhlena na slova + kontrolni slovo


def main(path: str) -> int:
    cfg = yaml.load(open(path, encoding="utf-8"), Loader=Loader)
    total = 0
    print(f"{'id':22} {'typ':12} slova  offset")
    for g in cfg.get("globals", []):
        if not g.get("restore_value"):
            continue
        t = g["type"]
        if t == "std::string":
            n = words(int(g.get("max_restore_data_length", 63)) + 1)
        elif t in ("int", "float", "uint32_t", "int32_t"):
            n = words(4)
        elif t in ("bool", "uint8_t", "int8_t"):
            n = words(1)
        else:
            print(f"neznamy typ {t} u {g['id']}")
            return 2
        print(f"{g['id']:22} {t:12} {n:5}  {total}")
        total += n
    after = sum(AFTER_GLOBALS.values())
    print(f"globals celkem: {total} slov, za nimi {after} (reset + WiFi + API), limit {FLASH_WORDS}")
    free = FLASH_WORDS - total - after
    print(f"volno: {free} slov (pozadovana rezerva {RESERVE})")
    if free < RESERVE:
        print("CHYBA: ulozena nastaveni se nevejdou, WiFi by se neulozila!")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "ghp-mm10.yaml"))
