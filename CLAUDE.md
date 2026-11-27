# Kontext projektu pro Claude Code

- Komunikace s uživatelem probíhá česky.
- Cíl: WiFi brána na Wemos D1 mini PRO (ESP8266) pro tepelné čerpadlo Grundig GHP-MM10
  s ovladačem GR-LC07. Poslech RS485 sběrnice (Modbus RTU 9600 8N1, ovladač = slave 240)
  a omezený zápis. Webserver, později Home Assistant (`api:`).
- Build: ESPHome z `.venv`, vždy přes `esphome.cmd` / `sestav-firmware.cmd` (nastavuje cestu k toolchainu).
  Konfigurace `ghp-mm10.yaml`, komponenta `components/ghp_mm/`. Testy bez čerpadla: `tools/e2e_test.py`
  (USB-RS485 převodník CH340 jde otevřít jen jednou po připojení).
- Převodník MAX487 (5 V): RO přes dělič do D7, DI z D8, DE z D1 (10k pull-down), /RE na GND.

## Pravidla

- **Uložená nastavení (flash ESP8266):** záznamy se ukládají za sebou v pořadí vzniku.
  Nikdy nepřidávej, neodebírej ani nepřehazuj `globals` s `restore_value` a nepřidávej entity
  s `restore_value: true` nebo `restore_mode: RESTORE_*`. Jinak se ztratí WiFi, hesla
  a číslo zařízení. Pro nové nastavení použij rezervu `g_res_int_*` / `g_res_str_*`
  (id nepřejmenovávat). Na všechna uložená nastavení je ve flash jen 128 slov (512 B) a WiFi
  (26 slov) je až za globals. Při přeplnění se WiFi tiše neuloží, proto `tools/check_prefs.py`
  (spouští ho `sestav-firmware.cmd`) musí hlásit OK. Změny globals se zapisují do flash až
  při periodickém ukládání (60 s) nebo při explicitním `global_preferences->sync()`. Při OTA
  se do flash nezapisuje, takže na uložení při restartu po OTA nespoléhat. Verzi ESPHome (`requirements.txt`) neměň bez ověření, že WiFi přežije OTA.
- Zápis na sběrnici jen do registrů povolených v `is_write_allowed` (`ghp_mm.cpp`). Nové registry
  nebo rozsahy přidávej jen se souhlasem uživatele. Mapu registrů pro MM10 ber jako neověřenou,
  dokud ji uživatel neporovná s displejem ovladače.
- Firmware nahrávej do zařízení jen se souhlasem uživatele.
