@echo off
setlocal
cd /d "%~dp0"
title Online Lecture Attendance - Local Server

echo ==================================================
echo       ONLINE LECTURE ATTENDANCE PORTAL
echo       Local PC - No virtual environment
echo ==================================================
echo.

set "PY=py"
where py >nul 2>nul
if errorlevel 1 (
    set "PY=python"
    where python >nul 2>nul
    if errorlevel 1 (
        echo ERROR: Python was not found.
        echo Install Python 3.10 or newer from https://www.python.org/downloads/
        echo During installation, tick "Add Python to PATH".
        pause
        exit /b 1
    )
)

%PY% --version
if errorlevel 1 (
    echo ERROR: Could not start Python.
    pause
    exit /b 1
)

echo.
echo Installing required packages for your Windows user (no venv)...
%PY% -m pip install --user --upgrade pip
if errorlevel 1 goto install_error
%PY% -m pip install --user -r requirements.txt
if errorlevel 1 goto install_error

echo.
echo Preparing the local database...
%PY% manage.py migrate
if errorlevel 1 goto migrate_error

set "CF="
where cloudflared >nul 2>nul
if not errorlevel 1 set "CF=cloudflared"
if exist "%~dp0cloudflared.exe" set "CF=%~dp0cloudflared.exe"

taskkill /f /im cloudflared.exe >nul 2>nul
if exist tunnel.log del /q tunnel.log >nul 2>nul

if "%CF%"=="" goto local_only

echo.
echo Starting the public student link - Cloudflare Tunnel...
start "" /b cmd /c ""%CF%" tunnel --url http://127.0.0.1:8001 > tunnel.log 2>&1"

rem Wait for the public address, show it, and open the portal on it.
start "" /b powershell -NoProfile -Command "$u=$null; for($i=0;$i -lt 90 -and -not $u;$i++){ Start-Sleep 1; try{ $t=Get-Content tunnel.log -Raw -ErrorAction Stop; if($t -match 'https://[a-z0-9-]+\.trycloudflare\.com'){ $u=$Matches[0] } }catch{} }; if($u){ Write-Host ''; Write-Host '=================================================='; Write-Host ' PUBLIC STUDENT ADDRESS (students only):'; Write-Host (' '+$u); Write-Host ' Teachers: log in at http://127.0.0.1:8001 on this PC.'; Write-Host '=================================================='; Start-Sleep 2; Start-Process 'http://127.0.0.1:8001/' } else { Write-Host 'Could not get the public address. Check your internet connection.' }"

echo.
echo Portal is starting. Keep this window open while using the portal.
echo Press CTRL+C in this window to stop everything.
echo.
set "STUDENT_ONLY_PUBLIC=1"
%PY% manage.py runserver 127.0.0.1:8001
taskkill /f /im cloudflared.exe >nul 2>nul
goto end

:local_only
echo.
echo NOTE: cloudflared was not found, so links will only work on this PC.
echo To let students open the link from their own PC, install cloudflared once:
echo     winget install Cloudflare.cloudflared
echo then run this file again. 
echo.
start "" "http://127.0.0.1:8001/"
echo Portal is running at http://127.0.0.1:8001/
echo Keep this window open while using the portal.
echo Press CTRL+C in this window to stop the server.
echo.
%PY% manage.py runserver 127.0.0.1:8001
goto end

:install_error
echo.
echo Package installation failed. Check your internet connection and Python pip.
pause
exit /b 1

:migrate_error
echo.
echo Database migration failed. Please share the error shown above.
pause
exit /b 1

:end
endlocal
