@echo off
setlocal
cd /d "%~dp0"

echo Installing build dependencies into the Python 3 environment...
py -3 -m pip install --upgrade pip
if errorlevel 1 goto :error
py -3 -m pip install --upgrade pyinstaller customtkinter "yt-dlp[default]" yt-dlp-ejs imageio-ffmpeg pillow
if errorlevel 1 goto :error

echo Checking that imageio_ffmpeg is available to this same Python...
py -3 -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
if errorlevel 1 goto :error

echo Building TOTALITY.exe...
py -3 -m PyInstaller --noconfirm --clean --onefile --windowed --name "TDownloader" --icon="icon.ico" --add-data "piz1.gif;." --add-data "piz2.gif;." --add-data "Adult-Swim-Font.ttf;." --collect-all customtkinter --collect-all PIL --collect-all imageio_ffmpeg --hidden-import=yt_dlp --hidden-import=yt_dlp_ejs ytp_exe.py
if errorlevel 1 goto :error

echo.
echo Build complete: dist\TDownloader.exe
pause
exit /b 0

:error
echo.
echo Build failed. Read the error above.
pause
exit /b 1
