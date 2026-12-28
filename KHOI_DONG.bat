@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Thi Python LAN - May giang vien
where py >nul 2>&1
if not errorlevel 1 (
  py -3 --version
  py -3 -X utf8 server.py
) else (
  python --version
  python -X utf8 server.py
)
pause
