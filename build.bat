@echo off
rem Builds vicdrive.prg from game.json and game.asm, packed by tools/pack.py.
rem The packer isn't optional: the game's image runs up to $1FFF, through the screen
rem RAM that BASIC writes READY and RUN over.
cd /d "%~dp0"
if not exist gen mkdir gen
python tools\build_data.py || exit /b 1
C:\app\acme\acme.exe -f cbm -o gen\vicdrive.raw.prg -l gen\labels.txt game.asm || exit /b 1
python tools\pack.py gen\vicdrive.raw.prg gen\labels.txt vicdrive.prg || exit /b 1
echo built vicdrive.prg
