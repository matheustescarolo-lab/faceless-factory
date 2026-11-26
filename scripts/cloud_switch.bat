@echo off
rem Sube el workflow de produccion en la nube. Log: output\logs\git.log
chcp 65001 >nul
cd /d "%~dp0.."
set LOG=output\logs\git.log
echo ===== %date% %time% ===== > %LOG%
git pull -q --rebase >> %LOG% 2>&1
copy /Y scripts\github_workflow_daily_video.yml .github\workflows\daily_video.yml >> %LOG% 2>&1
git add -A >> %LOG% 2>&1
git commit -q -m "ci: produccion automatica en GitHub Actions 2x/dia + aviso Telegram" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01DMrh3EVYVihop9JySuC83V" >> %LOG% 2>&1
git push >> %LOG% 2>&1
echo PUSH_EXIT %errorlevel% >> %LOG%
