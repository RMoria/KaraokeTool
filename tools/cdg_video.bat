@echo off
rem KaraokeTool - a karaoke video of our own from a CD+G disc track (v1.0.66).
rem
rem   tools\cdg_video.bat "C:\path\to\song.cdg" [--lyrics lyrics.txt]
rem
rem The video goes to the folder cdg_videos beside the .cdg; no project is
rem made. Reads the text with Tesseract when it is installed, else with the
rem program's text reader (rapidocr-onnxruntime), installed here when missing.
setlocal
cd /d "%~dp0.."
set "PY=venv\Scripts\python.exe"
if not exist "%PY%" (
    echo The program environment is not there yet; start KaraokeToolGUI.bat once.
    exit /b 1
)
where tesseract >nul 2>nul
if errorlevel 1 if not exist "C:\Program Files\Tesseract-OCR\tesseract.exe" (
    "%PY%" -c "import rapidocr_onnxruntime" >nul 2>nul
    if errorlevel 1 (
        echo The text reader is not installed yet ^(about 90 MB^).
        choice /C YN /M "Install it now [Y/N]"
        if errorlevel 2 exit /b 1
        "%PY%" -m pip install rapidocr-onnxruntime
        if errorlevel 1 exit /b 1
    )
)
"%PY%" tools\cdg_video.py %*
