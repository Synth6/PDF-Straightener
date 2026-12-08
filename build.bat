@echo off
cd /d "%~dp0"
py -m venv .venv
if errorlevel 1 goto fail
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto fail
set "ICON="
if exist "app.ico" set ICON=--icon=app.ico --add-data "app.ico;."
python -m PyInstaller --noconfirm --clean --onefile --windowed --name PDF-Straightener %ICON% app.py
if errorlevel 1 goto fail
echo EXE created in dist\PDF-Straightener.exe
pause
exit /b 0
:fail
echo Build failed.
pause
exit /b 1
