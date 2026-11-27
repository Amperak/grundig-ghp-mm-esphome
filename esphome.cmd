@echo off
rem Spousti ESPHome z .venv projektu. Toolchain ESP8266 se uklada do .esphome\,
rem protoze vychozi cache v AppData\Local Windows u aplikace Claude presmerovava
rem a build pak nenasel hlavickove soubory.
set ESPHOME_ARDUINO8266_PREFIX=%~dp0.esphome\arduino8266
set PYTHONUTF8=1
"%~dp0.venv\Scripts\esphome.exe" %*
