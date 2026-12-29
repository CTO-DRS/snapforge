@echo off
REM Build SnapForge.exe for Windows (x64). Requires Python 3.10+ on PATH.
setlocal
cd /d "%~dp0"

where py >nul 2>nul && (set PYCMD=py -3) || (set PYCMD=python)

echo [1/4] Creating virtual environment...
%PYCMD% -m venv .venv || goto :err
call .venv\Scripts\activate.bat

echo [2/4] Installing dependencies...
python -m pip install --upgrade pip >nul
pip install -r requirements.txt pyinstaller || goto :err

echo [3/4] Building with PyInstaller...
pyinstaller snapforge.spec --noconfirm || goto :err

echo [4/4] Done!
echo   - EXE: dist\SnapForge.exe
echo   - Installers/assets: dist\
endlocal
exit /b 0

:err
echo BUILD FAILED - see output above.
exit /b 1
