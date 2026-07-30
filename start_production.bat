@echo off
title SA Systems - Production Server
echo.
echo  ==========================================
echo   SA Systems - Production Server
echo  ==========================================
echo.

if not exist venv\Scripts\activate.bat (
    echo  ERROR: venv not found. Run setup first - see docs\PRODUCTION_DEPLOYMENT.md
    pause
    exit /b 1
)
call venv\Scripts\activate.bat

set DJANGO_ENV=prod

echo  Applying database migrations...
python manage.py migrate --noinput
if errorlevel 1 (
    echo  Migration failed - see the error above. Server not started.
    pause
    exit /b 1
)

echo  Collecting static files...
python manage.py collectstatic --noinput
if errorlevel 1 (
    echo  collectstatic failed - see the error above. Server not started.
    pause
    exit /b 1
)

echo.
echo  Starting server on port 80 (http://SA-system.local)...
echo  DO NOT CLOSE THIS WINDOW while the clinic is using the app.
echo  To stop the server, close this window.
echo.
echo  NOTE: binding to port 80 requires this window to be "Run as Administrator".
echo  If you see a permission error, either run as Administrator, or edit this
echo  file to use --port=8000 instead (staff then browse to http://SA-system.local:8000)
echo.

waitress-serve --host=0.0.0.0 --port=80 config.wsgi:application
pause
