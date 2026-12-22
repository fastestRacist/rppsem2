@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv
  if errorlevel 1 (
    echo Install Python 3.12 from python.org
    pause
    exit /b 1
  )
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
set "DATABASE_URL=sqlite:///./demo.db"
.venv\Scripts\python.exe -m scripts.create_schema
if errorlevel 1 exit /b 1
start "" powershell -NoProfile -Command "for($i=0;$i -lt 30;$i++){try{if((Invoke-WebRequest -UseBasicParsing http://localhost:8000/health -TimeoutSec 2).StatusCode -eq 200){Start-Process 'http://localhost:8000';exit}}catch{};Start-Sleep -Seconds 1}"
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
