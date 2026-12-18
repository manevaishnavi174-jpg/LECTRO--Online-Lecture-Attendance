@echo off
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py manage.py createsuperuser
) else (
  python manage.py createsuperuser
)
pause
