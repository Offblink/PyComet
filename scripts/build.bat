@echo off
cd /d "%~dp0.."
pyinstaller --noconfirm --onefile --windowed --icon icon.ico main.py
