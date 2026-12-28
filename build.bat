@echo off
cd /d "%~dp0"
if not exist .venv python -m venv .venv || goto :erreur
call .venv\Scripts\activate
pip install -r requirements.txt || goto :erreur
pip install -U pyinstaller yt-dlp || goto :erreur

set ICONE=
if exist app.ico set ICONE=--icon app.ico

pyinstaller --noconfirm --clean --windowed --name YouTubeDownloaderPro %ICONE% ^
  --add-data "assets;assets" ^
  --add-data "src\style.qss;src" ^
  --collect-all yt_dlp ^
  main.py || goto :erreur

echo.
echo Termine : dist\YouTubeDownloaderPro
pause
exit /b 0

:erreur
echo.
echo La construction a echoue. Copiez le message affiche ci-dessus.
pause
exit /b 1