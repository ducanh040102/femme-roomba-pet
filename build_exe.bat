@echo off
cd /d "%~dp0"
echo Building FemmeSouleRoomba.exe ...
python -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --windowed ^
  --name "FemmeSouleRoomba" ^
  --icon "tray.ico" ^
  --add-data "TYPEC_01_pet.webp;." ^
  --add-data "tray.ico;." ^
  --add-data "quotes.json;." ^
  --add-data "voice_lines.json;." ^
  --add-data "assets\*.png;assets" ^
  --add-data "hover\*.webp;hover" ^
  --add-data "hover\meta.json;hover" ^
  --add-data "library\femme_soule\*.gif;library/femme_soule" ^
  --add-data "library\femme_soule\*.webp;library/femme_soule" ^
  --add-data "library\darling\*.gif;library/darling" ^
  --add-data "library\darling\*.webp;library/darling" ^
  taskbar_roomba.py
if %errorlevel% neq 0 (
    echo BUILD FAILED!
    exit /b %errorlevel%
)
echo.
echo BUILD SUCCESS: "%~dp0dist\FemmeSouleRoomba.exe"
