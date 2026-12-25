@echo off
rem Double-click to download the latest NBA results and update the forecast.
cd /d "%~dp0"
set PY=python
where py >nul 2>nul && set PY=py -3
%PY% -c "import pandas, pyarrow, requests, scipy, sklearn" 2>nul || %PY% -m pip install -r requirements.txt
%PY% src\update.py || goto fail
echo.
echo Update finished.
if not "%1"=="auto" pause
exit /b 0
:fail
echo.
echo The update stopped. The message above says why.
if not "%1"=="auto" pause
exit /b 1
