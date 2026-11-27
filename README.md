# GHP-MM10 WiFi brána (ESPHome, Wemos D1 mini PRO)

WiFi brána pro tepelné čerpadlo **Grundig GHP-MM10** s ovladačem **GR-LC07**.
ESP8266 poslouchá RS485 sběrnici mezi jednotkou a ovladačem a hodnoty
ukazuje na vlastní webové stránce. Umí i omezeně zapisovat: režim, zapnutí
a žádané teploty. Stejné entity jsou přes API i v Home Assistantu.

> Projekt je amatérský, bez vazby na výrobce. Zápis do ovladače je ověřený
> jen na jednom GHP-MM10. Používáš ho na vlastní riziko.

Popis protokolu pochází z projektu
[a1bert01/GHP-MM-sniffer](https://github.com/a1bert01/GHP-MM-sniffer) (GPL-3.0).
Kód komponenty je napsaný znovu pro ESPHome.

## Jak to funguje

- Sběrnice: Modbus RTU, 9600 8N1. **Master je jednotka**, ovladač je slave **240**.
- Jednotka do ovladače zapisuje (0x10) provozní data: registry 300–339 a 1000–1004.
- Jednotka z ovladače čte (0x03) nastavení: registry 2000–2006 a servisní 2100–2198.
- ESP jen poslouchá. Zápis (0x06 do ovladače) vloží hned po odpovědi ovladače
  na čtení, jen když:
  1. je zapnutý přepínač **Povolit zápis** (sám se vypne po nastavitelné době, výchozí 30 min, 0 = nikdy; po restartu je vždy vypnutý),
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
- převodník RS485 **MAX487** (holý čip, 5 V) + odpory 1k, 2k, 10k a kondenzátor 100 nF. Výstup RO jde přes dělič, GPIO ESP8266 nejsou 5V tolerantní.
- step-down měnič 12 V → 5 V (napájení z oranžového vodiče konektoru)

### Zapojení

Konektor JST SM (4 piny) mezi jednotkou a ovladačem. Zapojuje se **paralelně**,
ovladač zůstává připojený.

| Vodič | Význam | Kam |
|---|---|---|
| červený | RS485 A | pin 6 (A) MAX487 |
| hnědý | RS485 B | pin 7 (B) MAX487 |
| černý | GND | pin 5 MAX487, GND D1 mini, GND (−) měniče |
| oranžový | +12 V | vstup (+) měniče → výstup 5 V do pinu **5V** D1 mini a do pinu 8 MAX487 |

Převodník je holý čip **MAX487** (DIP-8 / SO-8) napájený z **5 V**. Na 3,3 V
je mimo specifikaci (4,75–5,25 V).

| MAX487 | Kam |
|---|---|
| 8 VCC | 5 V + kondenzátor 100 nF k GND (co nejblíž čipu) |
| 5 GND | GND |
| 1 RO | přes 1 kΩ do D7 (GPIO13), z D7 2 kΩ na GND (dělič 5 V → 3,3 V) |
| 2 /RE | přímo na GND (přijímač běží pořád) |
| 3 DE | D1 (GPIO5) + 10 kΩ z D1 na GND |
| 4 DI | D8 (GPIO15) |
| 6 A | červený vodič |
| 7 B | hnědý vodič |

Proč takhle:
- **/RE na GND:** RO nikdy neplave. ESP slyší i vlastní zápis (ozvěnu),
  komponenta ho přečte jako platný rámec 0x06 a nevadí jí to.
- **10k pull-down na DE:** během bootu je GPIO5 plovoucí a pull-down drží
  vysílač vypnutý. Sběrnice se tak při restartu ani OTA neruší. Po startu
  DE řídí firmware (`flow_control_pin`) a zapne ho jen na dobu odeslání
  zápisu, a to jen při zapnutém „Povolit zápis“.
- **DI na D8:** holý čip nemá na vstupech pull-upy, takže D8 zůstane při
  startu v nule (pull-down na desce D1 mini) a deska normálně nabootuje.
  Dokud je DE v nule, stav DI nic nevysílá.
- 3,3 V z ESP na DI a DE stačí, MAX487 bere jako logickou jedničku už 2 V.
- Zakončovací rezistor 120 Ω **nedávej**: sběrnice je krátká a už je zakončená.
- Místo MAX487 jde použít i varianta na 3,3 V (např. MAX3483). Pak odpadne
  dělič na RO a čip se napájí z 3V3. U modulů s automatickým řízením směru
  (bez DE/RE) smaž v YAML `flow_control_pin`.
- 12 V ani A/B nikdy nepřipojuj na piny ESP.
- Než začneš sahat do jednotky, odpoj napájení tepelného čerpadla.

## Instalace a nahrání

Potřebuješ:
- Windows 10/11 (návod a skripty `.cmd` jsou pro Windows, pro Linux/macOS viz níže),
- [Python 3.12](https://www.python.org/downloads/) (při instalaci zaškrtni „Add to PATH“),
- [Git](https://git-scm.com/download/win),
- ovladač USB převodníku na D1 mini PRO (CP210x od Silicon Labs).

```powershell
git clone https://github.com/Amperak/grundig-ghp-mm-esphome.git
cd grundig-ghp-mm-esphome
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt   # verze ESPHome je zamknutá, viz CLAUDE.md
copy secrets.yaml.example secrets.yaml   # a vyplň vlastní heslo pro OTA
```

První kompilace stáhne toolchain pro ESP8266 (několik set MB) a trvá pár minut.

Linux/macOS: místo `esphome.cmd` použij přímo `.venv/bin/esphome compile ghp-mm10.yaml`.
Nastavení `ESPHOME_ARDUINO8266_PREFIX` tam není potřeba. Kontrolu uložených nastavení
spustíš příkazem `.venv/bin/python tools/check_prefs.py ghp-mm10.yaml`.

Hotový firmware pro nahrání přes web vyrobí `.\sestav-firmware.cmd`. Skript zkontroluje
uložená nastavení, zkompiluje firmware a zkopíruje ho do `firmware\grundig-ota.bin`.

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
.\esphome.cmd logs ghp-mm10.yaml --device grundig.local
```

Webové rozhraní: `http://grundig.local` (nebo IP), výchozí uživatel `admin`, heslo `admin`.

Hlavní část webu se načítá z `oi.esphome.io`, takže prohlížeč potřebuje internet.
Brána sama internet nepotřebuje, nastavení WiFi přes AP a Home Assistant fungují i bez něj.
Barvu a tloušťku grafů upravuje `web/chart-style.js`.

### Nastavení WiFi

WiFi síť není ve firmwaru napevno. Při prvním startu, a kdykoli se ESP
nepřipojí k uložené síti déle než 2 minuty, vysílá AP **„Grundig nastaveni“** (u zařízení číslo N „GrundigN nastaveni“)
(výchozí heslo `12345678`).

1. Připoj se k AP z mobilu nebo PC. Stránka se otevře sama, jinak jdi na `http://192.168.4.1`.
2. Vyber síť ze seznamu, zadej heslo a ulož.
3. ESP se restartuje a připojí. Údaje se uloží do flash ESP.

ESP8266 umí jen 2,4 GHz sítě.

### Více bran v jedné síti (číslo zařízení)

Na webu v sekci **Nastavení brány** je „Číslo zařízení (po restartu)“ (0–99, výchozí 0):

| Číslo | Adresa | Název (web, HA) | Nastavovací AP |
|---|---|---|---|
| 0 | `grundig.local` | Grundig TČ | Grundig nastaveni |
| 1 | `grundig1.local` | Grundig TČ 1 | Grundig1 nastaveni |
| 2 | `grundig2.local` | Grundig TČ 2 | Grundig2 nastaveni |

Změna se projeví po „Restart brány“. Pak je web na nové adrese. Každá brána
musí mít jiné číslo. Home Assistant je rozliší i podle MAC adresy a entity
pojmenuje podle názvu (např. `sensor.grundig_tc_1_teplota_tuv`).

Postup pro tři čerpadla: nahrát stejný firmware do všech tří D1 mini, každé
připojit k WiFi a na webu nastavit číslo 1, 2 a 3. Do sítě je lepší
připojovat je po jednom, protože všechny začínají jako `grundig.local`.

### Automatické vypnutí zápisu

„Vypnout zápis po min (0=nikdy)“ v sekci Nastavení brány určuje,
za jak dlouho se „Povolit zápis“ sám vypne (výchozí 30 min). Změna platí hned,
i když je zápis zrovna zapnutý. Po restartu ESP je zápis vždy vypnutý, i při
hodnotě 0. Automatizace v HA ho proto má zapnout sama.

### Změna hesel

Výchozí hesla jsou slabá: AP `12345678`, web `admin` / `admin`. Změň je hned
po prvním přihlášení na webu v sekci **Nastavení brány**:

- **Heslo AP**: aspoň 8 znaků, projeví se po „Restart brány“.
- **Uživatel webu** a **Heslo webu** (aspoň 4 znaky): platí hned,
  prohlížeč se pak znovu zeptá na přihlášení.

Hesla se ukládají do flash ESP a zůstanou i po vypnutí napájení. Heslo pro
OTA (nahrávání z PC) je jen v `secrets.yaml`.

> **Pozor při aktualizaci firmwaru:** ESP8266 ukládá nastavení do flash
> v pořadí, v jakém je firmware vytváří. Když nová verze firmwaru **přidá
> nějaké ukládané nastavení**, posunou se ostatní a uložená WiFi (případně
> i další nastavení) se ztratí. ESP pak po 2 minutách vysílá nastavovací AP
> a WiFi je potřeba zadat znovu. Běžné úpravy (nové senzory, změny textů)
> to nezpůsobují.

**Tovární nastavení** (smaže WiFi i hesla, vrátí výchozí `12345678` a `admin`/`admin`):
- na webu tlačítko „Tovární reset (smaže vše)“, nebo
- **5× zmáčknout tlačítko RST na D1 mini**. Mezi stisky nech ESP vždy
  naběhnout (asi 1–2 s), ale nečekej déle než 10 s. Počítá se i 5× vypnutí
  a zapnutí napájení. Po pátém stisku se ESP vymaže a vysílá AP.

Krajní možnost, když nic z toho nejde: smazat flash přes USB a nahrát firmware znovu:

```powershell
.venv\Scripts\esptool --port COM7 erase-flash
```

```powershell
.\esphome.cmd upload ghp-mm10.yaml --device COM7
```

### Nahrání firmwaru přes web

Po prvním nahrání přes USB jdou další verze nahrát přímo z webové stránky:

1. Na PC sestav firmware: `.\sestav-firmware.cmd`. Výsledek je
   `firmware\grundig-ota.bin`.
2. Na `http://grundig.local` v sekci **OTA Update** vyber tento soubor a nahraj.
3. ESP se samo restartuje. WiFi i hesla zůstanou.

Nahrávej jen `*-ota.bin` sestavený z tohoto projektu.

## Postup oživení

1. Nahrát firmware, připojit ke sběrnici, **zápis nechat vypnutý**.
2. V sekci Diagnostika musí „Platné rámce“ růst a „Komunikace s jednotkou“ musí být ON.
   Když rámce nejdou, prohoď A/B.
3. Porovnat hodnoty s displejem ovladače: režim, žádané teploty a teploty v menu M + šipka dolů.
   Pro detailní ladění dej `log_frames: true`.
4. Až hodnoty sedí, zapnout „Povolit zápis“ a zkusit změnit žádanou teplotu
   o 1 °C. Na ovladači se musí změnit a „Zápisy potvrzené“ se zvýší.

## Home Assistant

API je zapnuté (`api:`, port 6053) a funguje bez internetu. Šifrovací klíč
ve firmwaru **není**. Při přidání brány ho vygeneruje Home Assistant, pošle ho
do brány a uloží si ho u sebe. Každá brána tak má vlastní klíč a na webu
brány se nikde nezobrazuje.

1. Bránu připoj k WiFi a nastav jí číslo zařízení (u více bran).
2. V HA: Nastavení → Zařízení a služby. HA by měl bránu najít sám
   („Objeveno: grundig“). Jinak přidej integraci **ESPHome** a zadej
   `grundig.local` nebo IP adresu.
3. HA si klíč nastaví sám. Pokud se zeptá na šifrovací klíč, tvoje verze HA
   automatické nastavení klíče neumí. Pak je potřeba klíč dát do firmwaru
   (`api: encryption: key: !secret api_key`).

Bez připojeného HA se brána nerestartuje (`reboot_timeout: 0s`).
Klíč smaže tovární nastavení (5× RST). Bránu pak v HA přidej znovu.

## Licence

GPL-3.0, viz [LICENSE](LICENSE). Popis protokolu vychází z
[a1bert01/GHP-MM-sniffer](https://github.com/a1bert01/GHP-MM-sniffer) (také GPL-3.0).
