@echo off
rem Builds, then runs in VICE as an unexpanded PAL VIC-20.
cd /d "%~dp0"
call "%~dp0build.bat" || exit /b 1
start "" C:\app\vice3.10\bin\xvic.exe -pal -memory none -autostart vicdrive.prg
