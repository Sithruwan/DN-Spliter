@echo off
cd /d "%~dp0"
if not exist .venv (
  python -m venv .venv
)
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\pip install -r requirements.txt pyinstaller
.venv\Scripts\pyinstaller --noconfirm --clean --windowed --name DNSplitter ^
  --collect-data customtkinter ^
  --collect-all tkinterdnd2 ^
  --collect-all rapidocr ^
  app.py
echo.
echo Done. Your app is in dist\DNSplitter\DNSplitter.exe
pause
