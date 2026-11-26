@echo off
rem Programa el lote diario y sube los cambios a GitHub. Log: output\logs\finalize.log
chcp 65001 >nul
cd /d "%~dp0.."
set LOG=output\logs\finalize.log
echo ===== %date% %time% ===== > %LOG%
del output\logs\finalize.done 2>nul
set PY=.venv\Scripts\python.exe

echo [1] DRY_RUN=1 hasta tener claves de publicacion >> %LOG%
%PY% -c "import pathlib;p=pathlib.Path('.env');t=p.read_text(encoding='utf-8-sig');t=t if 'DRY_RUN=' in t else t.rstrip()+'\nDRY_RUN=1\n';p.write_text(t,encoding='utf-8');print([l.split('=')[0] for l in t.splitlines() if '=' in l])" >> %LOG% 2>&1

echo [2] tarea programada >> %LOG%
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\schedule_windows.ps1 >> %LOG% 2>&1
schtasks /Query /TN FacelessFactoryBatch >> %LOG% 2>&1

echo [3] git >> %LOG%
git remote -v >> %LOG% 2>&1
git branch --show-current >> %LOG% 2>&1
git add -A >> %LOG% 2>&1
git status --short >> %LOG% 2>&1
git commit -q -m "feat: storyboard V2, graficas sin choques, Ken Burns, mezcla de audio, lote y programacion" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01DMrh3EVYVihop9JySuC83V" >> %LOG% 2>&1
git push >> %LOG% 2>&1
echo GIT_EXIT %errorlevel% >> %LOG%
git log --oneline -1 >> %LOG% 2>&1
echo done > output\logs\finalize.done
