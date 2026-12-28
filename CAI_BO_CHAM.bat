@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Cai dat bo cham Python
docker info >nul 2>&1
if errorlevel 1 (
 echo Hay cai va mo Docker Desktop, cho den khi Docker khoi dong xong.
 pause
 exit /b 1
)
echo Dang xay dung bo cham. Lan dau can ket noi Internet.
docker build -t thi-python-grader:local .
if errorlevel 1 (
 echo Cai dat that bai. Kiem tra Docker va Internet.
) else (
 echo Cai dat bo cham thanh cong.
)
pause
