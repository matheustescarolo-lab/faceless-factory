@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set LOG=output\logs\git.log
echo ===== %date% %time% ===== > %LOG%
copy /Y scripts\github_workflow_daily_video.yml .github\workflows\daily_video.yml >> %LOG% 2>&1
git add -A >> %LOG% 2>&1
git ls-files .env >> %LOG% 2>&1
git commit -q -m "feat: publicacion gratis directa a YouTube Shorts e Instagram Reels" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01DMrh3EVYVihop9JySuC83V" >> %LOG% 2>&1
git pull --rebase >> %LOG% 2>&1
git push >> %LOG% 2>&1
echo PUSH_EXIT %errorlevel% >> %LOG%
git log --oneline -3 >> %LOG% 2>&1
