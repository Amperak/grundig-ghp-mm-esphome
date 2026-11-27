# GHP-MM10 WiFi brána (ESPHome, Wemos D1 mini PRO)

WiFi brána pro tepelné čerpadlo **Grundig GHP-MM10** s ovladačem **GR-LC07**.
ESP8266 poslouchá RS485 sběrnici mezi jednotkou a ovladačem a hodnoty
ukazuje na vlastní webové stránce. Umí i omezeně zapisovat: režim, zapnutí
a žádané teploty. Později jde zapnout `api:` a stejné entity budou v Home Assistantu.

Popis protokolu pochází z projektu
[a1bert01/GHP-MM-sniffer](https://github.com/a1bert01/GHP-MM-sniffer) (GPL-3.0).
Kód komponenty je napsaný znovu pro ESPHome.

## Jak to funguje

- Sběrnice: Modbus RTU, 9600 8N1. **Master je jednotka**, ovladač je slave **240**.
- Jednotka do ovladače zapisuje (0x10) provozní data: registry 300–339 a 1000–1004.
- Jednotka z ovladače čte (0x03) nastavení: registry 2000–2006 a servisní 2100–2198.
- ESP jen poslouchá. Zápis (0x06 do ovladače) vloží hned po odpovědi ovladače
  na čtení, jen když:
  1. je zapnutý přepínač **Povolit zápis** (po 30 min se sám vypne, po restartu je vypnutý),
  2. registr a hodnota jsou v povoleném rozsahu (`is_write_allowed` v `components/ghp_mm/ghp_mm.cpp`).
- Zápis se počítá za potvrzený, až když jednotka při dalším čtení uvidí novou hodnotu.
  Jinak se zopakuje, nejvýš třikrát.

### Mapa registrů

| Registr | Význam | Stav |
|---|---|---|
| 2000 | režim (1 chlazení, 2 topení, 4 auto, 8 TUV, 9 chl.+TUV, 10 top.+TUV) | podle sniferu |
| 2001 | zapnuto (0/1) | podle sniferu |
| 2002 | bitová maska, bit 4 = noční režim | jen čtení |
| 2003 | žádaná teplota chlazení | **neověřeno** |
| 2004 | žádaná teplota topení | podle HA konfigurace sniferu |
| 2005 | žádaná teplota TUV | podle HA konfigurace sniferu |
| 2006 | ? | nepoužito |
| 1000 | stav: bit 0 návrat oleje, bit 1 odmrazování, bit 2 protimrazová ochrana | podle sniferu |
| 1001/1002/1003 | zpátečka / TUV / výstup | podle sniferu |
| 1004 | porucha (20481 = 0x5001 = P01) | dekódování **neověřeno** |
| 300–339 | provozní parametry (menu M + šipka dolů) | podle HA konfigurace sniferu |

Pro MM10 je to potřeba ověřit porovnáním s displejem ovladače. Autor sniferu
má MM08.

## Hardware

- Wemos D1 mini PRO (ESP8266, 16 MB flash)
- modul RS485 **na 3,3 V** (MAX3485 / SP3485). Ne MAX485 na 5 V, GPIO ESP8266 nejsou 5V tolerantní.
- step-down měnič 12 V → 5 V (napájení z oranžového vodiče konektoru)

### Zapojení

Konektor JST SM (4 piny) mezi jednotkou a ovladačem. Zapojuje se **paralelně**,
ovladač zůstává připojený.

| Vodič | Význam | Kam |
|---|---|---|
| červený | RS485 A | A modulu RS485 |
| hnědý | RS485 B | B modulu RS485 |
| černý | GND | GND modulu, GND D1 mini, GND (−) měniče |
| oranžový | +12 V | vstup (+) měniče → výstup 5 V do pinu **5V** D1 mini |

| D1 mini | GPIO | Modul RS485 |
|---|---|---|
| D7 | GPIO13 (RX) | RO |
| D8 | GPIO15 (TX) | DI |
| D1 | GPIO5 | DE + /RE (spojené) |
| 3V3 | – | VCC |
| G | – | GND |

Pozor:
- **D8 (GPIO15) musí být při startu v nule.** Když má modul na DI pull-up
  (u levných modulů bývá 10k), D1 mini nenabootuje. Pak přidej pull-down
  4k7 z D8 na GND, nebo pull-up z modulu odstraň.
- Zakončovací rezistor 120 Ω na modulu **nezapojuj**: sběrnice je krátká a už je zakončená.
- 12 V ani A/B nikdy nepřipojuj na piny ESP.
- Než začneš sahat do jednotky, odpoj napájení tepelného čerpadla.

## Instalace a nahrání

```powershell
cd C:\Users\Amperak_W541\Claude_GHP
python -m venv .venv
.venv\Scripts\pip install esphome
copy secrets.yaml.example secrets.yaml   # a vyplň hesla a WiFi
```

ESPHome spouštěj přes `esphome.cmd`. Ten nastaví cestu k toolchainu do `.esphome\`
(s výchozí cestou v AppData build padal na chybějících hlavičkách).

Jen kompilace:

```powershell
.\esphome.cmd compile ghp-mm10.yaml
```

První nahrání přes USB (D1 mini zatím nepřipojuj ke sběrnici):

```powershell
.\esphome.cmd run ghp-mm10.yaml
```

Další nahrání už jdou přes WiFi (OTA) stejným příkazem.

Logy: UART0 je přesměrovaný na D7/D8, takže **po USB se nic nevypisuje**.
Logy jsou na webové stránce, nebo:

```powershell
.\esphome.cmd logs ghp-mm10.yaml --device ghp-mm10.local
```

Webové rozhraní: `http://ghp-mm10.local` (nebo IP), uživatel `admin`, heslo `web_password`.
Když se ESP nepřipojí k WiFi, vytvoří AP „GHP-MM10 nastaveni“.

## Postup oživení

1. Nahrát firmware, připojit ke sběrnici, **zápis nechat vypnutý**.
2. V sekci Diagnostika musí „Platné rámce“ růst a „Komunikace s jednotkou“ musí být ON.
   Když rámce nejdou, prohoď A/B.
3. Porovnat hodnoty s displejem ovladače: režim, žádané teploty a teploty v menu M + šipka dolů.
   Pro detailní ladění dej `log_frames: true`.
4. Až hodnoty sedí, zapnout „Povolit zápis“ a zkusit změnit žádanou teplotu
   o 1 °C. Na ovladači se musí změnit a „Zápisy potvrzené“ se zvýší.

## Home Assistant (později)

V `ghp-mm10.yaml` odkomentuj `api:`, do `secrets.yaml` přidej `api_key` a nahraj firmware.
HA zařízení najde sám. Webserver může běžet dál.
