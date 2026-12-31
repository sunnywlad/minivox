@echo off
cd /d "%~dp0"
if exist python\pythonw.exe (start "" python\pythonw.exe run.py) else (start "" venv\Scripts\pythonw.exe run.py)
