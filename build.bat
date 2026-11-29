@echo off
REM build.bat - bangun VidCloak standalone buat Windows
REM Pakai: klik-2x atau jalankan di cmd
setlocal
cd /d "%~dp0"

echo [1/4] venv build ...
python -m venv .buildvenv
call .buildvenv\Scripts\activate.bat

echo [2/4] install dependency ...
python -m pip install -q --upgrade pip
python -m pip install -q -r requirements.txt pyinstaller

echo [3/4] cek ffmpeg bin\
if not exist "bin\ffmpeg.exe" (
  echo     bin\ffmpeg.exe nol ada - bundle pakai ffmpeg PATH
)

echo [4/4] build ...
pyinstaller --clean --noconfirm vidcloak.spec

echo.
echo SELESAI -^> dist\VidCloak.exe
dir dist
endlocal
pause
