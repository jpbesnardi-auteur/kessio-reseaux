@echo off
REM Lance l interface (Windows). Premier lancement : installe les dependances.
cd /d "%~dp0"
if not exist .venv (
  python -m venv .venv
  .venv\Scripts\pip install -q -r requirements.txt
)
.venv\Scripts\python -m kessio_audio interface projets\mon_roman
pause
