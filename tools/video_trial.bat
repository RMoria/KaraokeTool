@echo off
rem KaraokeTool - read karaoke videos for their text and timing (v1.0.30).
rem
rem   tools\video_trial.bat "C:\path\to\videos" [--only part-of-name]
rem
rem Needs the text reader (rapidocr-onnxruntime) in the program environment;
rem it is installed here when it is missing. It is not part of the helpers.
setlocal
cd /d "%~dp0.."
set "PY=venv\Scripts\python.exe"
if not exist "%PY%" (
    echo The program environment is not there yet; start KaraokeToolGUI.bat once.
    exit /b 1
)
"%PY%" -c "import rapidocr_onnxruntime" >nul 2>nul
if errorlevel 1 (
    echo The text reader is not installed yet ^(about 90 MB^).
    choice /C YN /M "Install it now [Y/N]"
    if errorlevel 2 exit /b 1
    "%PY%" -m pip install rapidocr-onnxruntime
    if errorlevel 1 exit /b 1
)
"%PY%" tools\video_trial.py %*
