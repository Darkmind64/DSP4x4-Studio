@echo off
cd /d %~dp0
.venv\Scripts\python -m PyInstaller --noconfirm --clean --windowed --name "DSP4x4 Studio" --icon icon.ico --collect-submodules sounddevice --exclude-module tkinter main.py > build.log 2>&1
"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" installer.iss >> build.log 2>&1
echo FIN >> build.log
