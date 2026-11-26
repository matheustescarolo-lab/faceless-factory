@echo off
rem Primer commit + repo privado en GitHub. Log: output\logs\git.log
chcp 65001 >nul
cd /d "%~dp0.."
set LOG=output\logs\git.log
echo ===== %date% %time% ===== > %LOG%
git config user.name >nul 2>&1 || git config user.name "Matheus Tescarolo"
git config user.email >nul 2>&1 || git config user.email "matheustescarolo-lab@users.noreply.github.com"
git add -A >> %LOG% 2>&1
git ls-files .env >> %LOG% 2>&1
git commit -q -m "feat: storyboard V2, graficas sin choques, Ken Burns, mezcla de audio, lote y programacion" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01DMrh3EVYVihop9JySuC83V" >> %LOG% 2>&1
git branch -M main >> %LOG% 2>&1
git log --oneline -1 >> %LOG% 2>&1
where gh >> %LOG% 2>&1
if %errorlevel%==0 (
  gh auth status >> %LOG% 2>&1
  gh repo create matheustescarolo-lab/faceless-factory --private --source . --remote origin --push >> %LOG% 2>&1
) else (
  git remote add origin https://github.com/matheustescarolo-lab/faceless-factory.git >> %LOG% 2>&1
  git push -u origin main >> %LOG% 2>&1
)
echo PUSH_EXIT %errorlevel% >> %LOG%
git remote -v >> %LOG% 2>&1
echo done > output\logs\git.done
