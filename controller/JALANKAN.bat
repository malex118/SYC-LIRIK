@echo off
cd /d "%~dp0"
py -3 lirik_resolume.py
if errorlevel 1 (
  echo Jika Python belum terpasang, install Python 3 dengan tkinter terlebih dahulu.
  pause
)
