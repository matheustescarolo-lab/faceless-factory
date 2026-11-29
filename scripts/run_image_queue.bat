@echo off
chcp 65001 >nul
cd /d "%~dp0.."
.venv\Scripts\python.exe scripts\generate_library_cloudflare.py --run
.venv\Scripts\python.exe scripts\generate_library_cloudflare.py --status
pause
