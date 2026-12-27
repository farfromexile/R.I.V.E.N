@echo off
cd /d "%~dp0"
.\.venv\Scripts\python.exe scripts\gesture_demo.py --camera 4
pause
