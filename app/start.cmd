@echo off
rem Double-click to open Eqraa. Keep this window open while you use it.
cd /d "%~dp0.."
if exist .venv\Scripts\python.exe (.venv\Scripts\python.exe app\serve.py) else (python app\serve.py)
pause
