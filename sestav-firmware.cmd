@echo off
rem Zkompiluje firmware a zkopiruje ho do firmware\grundig-ota.bin
rem pro nahrani pres webovou stranku brany (sekce OTA Update).
"%~dp0.venv\Scripts\python.exe" -I "%~dp0tools\check_prefs.py" "%~dp0ghp-mm10.yaml" || exit /b 1
call "%~dp0esphome.cmd" compile "%~dp0ghp-mm10.yaml" || exit /b 1
if not exist "%~dp0firmware" mkdir "%~dp0firmware"
copy /y "%~dp0.esphome\build\grundig\.pioenvs\grundig\firmware.ota.bin" "%~dp0firmware\grundig-ota.bin" >nul || exit /b 1
echo.
echo Firmware pro web: %~dp0firmware\grundig-ota.bin
