@echo off
chcp 65001 >nul
cd /d "%~dp0.."
.venv\Scripts\python.exe scripts\test_cloudflare_image.py %*
if %ERRORLEVEL%==0 (
  start "" "work\qa\cloudflare_test.jpg"
)
pause
