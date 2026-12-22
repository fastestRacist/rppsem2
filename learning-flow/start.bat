@echo off
setlocal
cd /d "%~dp0"
docker info >nul 2>&1
if errorlevel 1 (
  echo Start Docker Desktop and try again.
  echo If Docker is unavailable, use start-demo.bat for SQLite demonstration.
  pause
  exit /b 1
)
if not exist .env (
  powershell -NoProfile -Command "$p=Read-Host 'Set local DB password (6-64 letters/digits)'; if($p -notmatch '^[A-Za-z0-9]{6,64}$'){Write-Host 'Invalid password'; exit 1}; [IO.File]::WriteAllText('.env','POSTGRES_PASSWORD='+$p); exit 0"
  if errorlevel 1 (
    pause
    exit /b 1
  )
)
docker compose up -d --build
if errorlevel 1 (
  echo Start failed. Run docker compose logs.
  pause
  exit /b 1
)
echo Waiting for API... 
powershell -NoProfile -Command "for($i=0;$i -lt 60;$i++){try{if((Invoke-WebRequest -UseBasicParsing http://localhost:8000/health -TimeoutSec 3).StatusCode -eq 200){exit 0}}catch{}; Start-Sleep -Seconds 2}; exit 1"
if errorlevel 1 (
  echo API unavailable. Check docker compose logs.
  pause
  exit /b 1
)
start "" http://localhost:8000
echo Application is running. To stop: docker compose down
pause
exit /b 0
