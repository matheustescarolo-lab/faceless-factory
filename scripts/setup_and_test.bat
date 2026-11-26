@echo off
rem Instala dependencias, actualiza el workflow y corre la prueba completa. Log: output\logs\setup.log
chcp 65001 >nul
cd /d "%~dp0.."
if not exist output\logs mkdir output\logs
set LOG=output\logs\setup.log
echo ===== %date% %time% ===== > %LOG%
del output\logs\setup.done 2>nul

set PY=.venv\Scripts\python.exe
if not exist %PY% set PY=python
echo [1] python: %PY% >> %LOG%
%PY% --version >> %LOG% 2>&1
%PY% -m pip install -q -r requirements.txt >> %LOG% 2>&1

echo [2] npm install >> %LOG%
pushd renderer
call npm install --no-audit --no-fund >> ..\%LOG% 2>&1
popd

echo [3] workflow >> %LOG%
copy /Y scripts\github_workflow_daily_video.yml .github\workflows\daily_video.yml >> %LOG% 2>&1

echo [4] .env voz >> %LOG%
%PY% -c "import pathlib,re;p=pathlib.Path('.env');t=p.read_text(encoding='utf-8-sig') if p.exists() else '';t=re.sub(r'(?m)^EDGE_TTS_VOICE=.*$','EDGE_TTS_VOICE=es-MX-JorgeNeural',t) if 'EDGE_TTS_VOICE=' in t else t.rstrip()+'\nEDGE_TTS_VOICE=es-MX-JorgeNeural\n';p.write_text(t,encoding='utf-8');print('keys:',[l.split('=')[0] for l in t.splitlines() if '=' in l and not l.startswith('#')])" >> %LOG% 2>&1

echo [5] prueba completa >> %LOG%
%PY% run_local_test.py >> %LOG% 2>&1
echo EXIT %errorlevel% >> %LOG%
echo done > output\logs\setup.done
