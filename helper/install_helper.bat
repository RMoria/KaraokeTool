@echo off
setlocal
rem KaraokeTool helper - install or update on another computer (v1.0.20;
rem v1.0.21: its log also goes to the laptop, KaraokeTool\logs\helpers;
rem v1.0.23: the shortcut starts the helper's window, with the icon;
rem ffmpeg through winget, which keeps it up to date; the work folder
rem kt_work lives in this helper folder on the share and is not copied;
rem PyTorch is tried, and Microsoft's Visual C++ runtime brought up to date
rem when torch does not load; WhisperX, the forced aligner, as on the
rem laptop; the Whisper model and the aligner's are fetched right away;
rem v1.0.24: the shortcut starts the helper without a console, in its
rem window from the first moment (pythonw, helper.py --start); what the
rem helper installed itself is written down, for "Helper verwijderen",
rem which install_helper.bat /remove does as well).
set "HELPER_VERSION=1.0.365"
rem
rem By hand: run this from the share, e.g.
rem   \\10.0.0.18\Tools\KaraokeTool\helper\install_helper.bat
rem Everything is installed on THIS computer, under
rem %LOCALAPPDATA%\KaraokeToolHelper; nothing is written to the share
rem except the helper's work later on. With an NVIDIA card the PyTorch
rem that works on the card is installed; an older card that turns out
rem unusable leaves the processor.
rem
rem /update: the helper keeps itself up to date. When it sees a newer
rem HELPER_VERSION on the share after a job, it stops, and its start file
rem runs a copy of this file with /update: nothing is asked (a question
rem with a time limit at most), and at the end the helper is started
rem again - the loop that keeps every helper on the laptop's version.
rem Python: 3.13 (tools\find_python.bat); an environment made with
rem another Python is made anew, the old one goes.
rem The logs go to the laptop under this computer's name as the helper
rem list shows it (``hostname``), not under %COMPUTERNAME%, which can be
rem another name altogether (v1.0.22).
set "UPDATE="
if /i "%~1"=="/update" set "UPDATE=1"
set "HOME_DIR=%LOCALAPPDATA%\KaraokeToolHelper"
set "OLD_HOME=%LOCALAPPDATA%\KaraokeToolHulp"
set "APP=%HOME_DIR%\app"
set "HOST=%COMPUTERNAME%"
for /f "delims=" %%H in ('hostname 2^>nul') do set "HOST=%%H"
if /i "%~1"=="/remove" goto :remove_helper
rem v1.0.24 (B655): what this helper installed itself, for its removal. A
rem helper from before kept no count: "unknown" (the owner: then it goes).
set "REC=%HOME_DIR%\installed_by_helper.txt"
rem v1.0.286 (the owner, 15 December: a new installation on Ninkear-Nel
rem found "remove after stopping" of an old one, and took itself off again
rem with the Python just installed): by hand, what the window asked last
rem time goes; with no working helper here, what is left of an old one too
rem (the program, its count of what it installed, its version).
if not defined UPDATE (
    for %%F in (remove.flag stop_now.flag stop_after_current.flag stop_before.json update_seen.flag waiting_retry.flag) do del "%HOME_DIR%\%%F" >nul 2>nul
    if not exist "%APP%\venv\Scripts\python.exe" (
        del "%REC%" >nul 2>nul
        del "%HOME_DIR%\installed_version.txt" >nul 2>nul
        if exist "%APP%" rd /s /q "%APP%" >nul 2>nul
    )
)
if not exist "%REC%" if exist "%HOME_DIR%\installed_version.txt" > "%REC%" echo unknown
if not exist "%HOME_DIR%\logs" mkdir "%HOME_DIR%\logs"
rem v1.0.121 (the owner: "Hij moet beide proberen. Eerst lokale adres,
rem daarna webadres. Onafhankelijk waar de installatie vandaan komt"): the
rem program of this version is taken from the first place that has it -
rem the laptop's address (share.txt), the folder this file is in, the
rem folder the update named ("/update <folder>"), and then the copy of the
rem web site (web_src; fetched now when it is not there yet).
set "SHARE="
set "FROM_WEB="
set "STORED="
if exist "%HOME_DIR%\share.txt" set /p STORED=<"%HOME_DIR%\share.txt"
set "WEB_SRC=%HOME_DIR%\web_src\KaraokeTool"
if defined STORED call :try_source "%STORED%"
for %%I in ("%~dp0..") do call :try_source "%%~fI"
if not "%~2"=="" call :try_source "%~2"
call :try_web
if not defined SHARE if exist "%APP%\venv\Scripts\python.exe" if exist "%APP%\tools\helper.py" (
    echo Not on the laptop's address; fetching the program from the web site...
    "%APP%\venv\Scripts\python.exe" "%APP%\tools\helper.py" --fetch-web >nul 2>nul
    call :try_web
)
rem nothing has it: the old way, so the messages below say where it looked
if not defined SHARE if defined UPDATE if defined STORED set "SHARE=%STORED%"
if not defined SHARE for %%I in ("%~dp0..") do set "SHARE=%%~fI"
rem v1.0.42 (B720): never two installations at once. One that started less
rem than three hours ago and is still going: an update stops here (the
rem running one starts the helper when it is done); by hand it is asked.
set "OTHER="
rem v1.0.105: running = the lock or the log written in the last 20 minutes
if exist "%HOME_DIR%\installing.lock" (
    powershell -NoProfile -Command "$l=Get-Item '%HOME_DIR%\installing.lock'; $g=Get-Item '%HOME_DIR%\logs\install_helper.log' -ErrorAction SilentlyContinue; $r=(Get-Date).AddMinutes(-20); if($l.LastWriteTime -gt (Get-Date).AddHours(-3) -and ($l.LastWriteTime -gt $r -or ($g -and $g.LastWriteTime -gt $r))){exit 1}" >nul 2>nul
    if errorlevel 1 set "OTHER=1"
)
if defined OTHER if defined UPDATE (
    echo Another installation of the helper is running on this computer; this one stops.
    timeout /t 10 >nul
    exit /b 0
)
if defined OTHER (
    echo Another installation of the helper seems to be running on this computer.
    choice /C YN /M "Install anyway [Y/N]"
    if errorlevel 2 exit /b 0
)
set "LOG=%HOME_DIR%\logs\install_helper.log"
if exist "%LOG%" move /y "%LOG%" "%HOME_DIR%\logs\install_helper_previous.log" >nul 2>nul
> "%LOG%" echo KaraokeTool helper - install_helper.bat %HELPER_VERSION% %~1 - %DATE% %TIME%
>> "%LOG%" echo Share: %SHARE%
>> "%LOG%" echo Folder: %HOME_DIR%
ver >> "%LOG%"
title KaraokeTool helper - installation %HELPER_VERSION%
rem While this runs, helper_start.bat does not start a second one.
> "%HOME_DIR%\installing.lock" echo %DATE% %TIME%
rem v1.0.167 (the owner: computers with "no sleep" fell asleep during an
rem update): this installation keeps the computer awake itself, apart from
rem the helper. v1.0.256 (the owner: "Alleen als het vinkje zo staat"):
rem only with the tick on; the new helper ends it when it takes over.
if exist "%HOME_DIR%\keep_awake.flag" if exist "%SHARE%\helper\keep_awake.ps1" (
    copy /y "%SHARE%\helper\keep_awake.ps1" "%HOME_DIR%\keep_awake_update.ps1" >nul 2>nul
    start "" /b powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "%HOME_DIR%\keep_awake_update.ps1" -Signal KaraokeToolHelperAwake -Minutes 240
)
rem v1.0.296 (17 December, BarWin10: the update stopped the running helper
rem while the laptop's share was away, and stood still): the share is looked
rem at first, for up to three minutes; still away at an update, the helper
rem goes on with the version it has and tries again later.
set "SHARE_TRIES=0"
:look_for_share
if exist "%SHARE%\KaraokeTool.py" goto :share_here
set /a SHARE_TRIES+=1
if %SHARE_TRIES% LSS 7 (
    >> "%LOG%" echo The share %SHARE% cannot be reached ^(try %SHARE_TRIES%^); again in 30 s.
    timeout /t 30 /nobreak >nul
    goto :look_for_share
)
if defined UPDATE if exist "%APP%\venv\Scripts\python.exe" (
    call :say The share %SHARE% cannot be reached; the update waits and the helper goes on with the version it has.
    goto :skip_update
)
:share_here
rem v1.0.42 (B720): a helper still running here stops first - its rounds go
rem back to the queue - so its files are not changed under it.
call :stop_running_helper

echo ============================================
echo  KaraokeTool helper %HELPER_VERSION% - installation
echo ============================================
echo Program on the share:  %SHARE%
echo Installing into:       %HOME_DIR%
echo.
if not exist "%SHARE%\KaraokeTool.py" (
    echo The folder %SHARE% holds no KaraokeTool.
    echo Start this file from the shared folder, e.g.
    echo   \\10.0.0.18\Tools\KaraokeTool\helper\install_helper.bat
    >> "%LOG%" echo No KaraokeTool found on %SHARE%.
    goto :error
)

rem ---- The program, fetched from the share -------------------------------
echo Fetching the program from the share...
rem v1.0.37: kt_data (the data sets, the videos, the store of separations)
rem and kt_code (copies of the code of test runs) grow next to the queue on
rem the laptop; they are no part of the program and are never copied.
rem v1.0.216 (3 December: the first helper update after the folders of
rem C:/Muziek moved into KaraokeTool copied ~107,000 files of nakijken over
rem the network and the helpers stood still): the owner's folders stay out
rem v1.0.291 (16 December: EDE-1PY1TM4's update failed on one file that
rem was briefly not on the share, and the laptop slept while it waited ten
rem minutes): a failed copy is tried twice more, half a minute apart
set "TRIES=0"
:copy_program
set /a TRIES+=1
robocopy "%SHARE%" "%APP%" /MIR /XD venv venv_separator models input output cache logs config _to_delete __pycache__ .git kt_work kt_data kt_code nakijken updates beheer archief web data verslagen karaokevideo /XF *.log /NFL /NDL /NJH /NJS /NP >> "%LOG%" 2>&1
set "COPIED=%ERRORLEVEL%"
if %COPIED% GEQ 8 if %TRIES% LSS 3 (
    >> "%LOG%" echo robocopy failed ^(try %TRIES%^); again in 30 s.
    timeout /t 30 /nobreak >nul
    goto :copy_program
)
rem What an earlier installation copied of them goes again.
if exist "%APP%\helper\kt_data" rd /s /q "%APP%\helper\kt_data" >nul 2>nul
if exist "%APP%\helper\kt_code" rd /s /q "%APP%\helper\kt_code" >nul 2>nul
rem v1.0.216 (the owner: what robocopy copied too much is cleared up):
rem the owner's folders a helper update of 1.0.207 copied go again.
for %%D in (nakijken updates beheer archief web data) do if exist "%APP%\%%D" rd /s /q "%APP%\%%D" >nul 2>nul
if exist "%APP%\docs\verslagen" rd /s /q "%APP%\docs\verslagen" >nul 2>nul
if exist "%APP%\tools\karaokevideo" rd /s /q "%APP%\tools\karaokevideo" >nul 2>nul
if %COPIED% GEQ 8 (
    echo Could not fetch the program from %SHARE%.
    >> "%LOG%" echo robocopy failed.
    goto :error
)
rem v1.0.40 (B714): the program fetched must be the version this installer
rem is - when the share was still being updated, it is tried again later.
rem v1.0.159: the helper version of the program (HELPER_VERSION), not its
rem own version - since 1.0.157 they differ when only the program changed.
findstr /c:"HELPER_VERSION = \"%HELPER_VERSION%\"" "%APP%\modules\__init__.py" >nul 2>nul
if errorlevel 1 (
    echo The program on the share is not complete yet.
    >> "%LOG%" echo The fetched program is not version %HELPER_VERSION% yet.
    goto :error
)

rem ---- Python 3.13 ---------------------------------------------------------
rem v1.0.286 (the owner: Python comes with the rest): never asked
set "ASK=auto"
set "HADPY="
call "%APP%\tools\find_python.bat" none
if "%PYVER%"=="3.13" set "HADPY=1"
call "%APP%\tools\find_python.bat" %ASK%
if not defined HADPY if "%PYVER%"=="3.13" call :record python
if defined HADPY call :record_present python
if not defined PYCMD (
    echo Python 3.13 was not found and could not be installed.
    echo Install Python 3.13 from https://www.python.org/downloads/ and
    echo run this file again.
    >> "%LOG%" echo No Python found.
    goto :error
)
set "TEE=%PYCMD% "%APP%\tools\tee_run.py" "%LOG%" --"
call :say [OK] Python %PYVER% found: %PYCMD%
call :say [OK] Program fetched to %APP%

rem ---- ffmpeg ------------------------------------------------------------
rem v1.0.23: through winget, for this user (no rights needed): at every
rem update of the helper winget brings it up to date too. A copy in the
rem program's bin folder still counts when there is one.
set "FFOK="
where ffmpeg >nul 2>nul && where ffprobe >nul 2>nul && set "FFOK=1"
if not defined FFOK if exist "%APP%\bin\ffmpeg.exe" if exist "%APP%\bin\ffprobe.exe" set "FFOK=1"
winget list -e --id Gyan.FFmpeg >nul 2>nul && %TEE% winget upgrade -e --id Gyan.FFmpeg --silent --accept-source-agreements --accept-package-agreements
if defined FFOK goto :ffmpeg_ok
call :say ffmpeg not found; installing it with winget...
%TEE% winget install -e --id Gyan.FFmpeg --scope user --accept-source-agreements --accept-package-agreements && call :record ffmpeg || call :say Note: installing ffmpeg failed; without ffmpeg the helper can do nothing.
rem v1.0.75: this window, and the helper it starts, see the new ffmpeg
rem at once (winget only changes the PATH of new windows).
set "PATH=%PATH%;%LOCALAPPDATA%\Microsoft\WinGet\Links"
goto :ffmpeg_done
:ffmpeg_ok
call :say [OK] ffmpeg found.
call :record_present ffmpeg
:ffmpeg_done

rem ---- An NVIDIA card? ------------------------------------------------------
set "CUDA="
where nvidia-smi >nul 2>nul && set "CUDA=1"
if defined CUDA (
    call :say NVIDIA card found; the versions that compute on the card are installed.
    %TEE% nvidia-smi
) else (
    call :say No NVIDIA card found; the helper computes on the processor.
)
rem cu126 still carries the older cards; a version found on both indexes
rem is taken from the card's (its local version label sorts higher).
set "TORCHIDX="
if defined CUDA set "TORCHIDX=--extra-index-url https://download.pytorch.org/whl/cu126"

rem v1.0.55 (B764): room first. BarWin10 ran out of disk on 29 September
rem halfway a model download, and a cut-off model file then spoilt every
rem Roformer round. Below MIN_FREE_GB nothing new is installed; Roformer
rem (several GB with its models) only with ROFORMER_FREE_GB free.
set "MIN_FREE_GB=3"
set "ROFORMER_FREE_GB=8"
rem v1.0.105 (BarWin10 could not update for lack of room): an update of a
rem helper whose environment stands needs little - the new program files and
rem a look by pip - so one GB is enough; below that the update is skipped
rem and the helper goes on with what it has, instead of failing.
set "KEEP_OLD="
if defined UPDATE if exist "%HOME_DIR%\app\venv\Scripts\python.exe" (
    set "MIN_FREE_GB=1"
    set "KEEP_OLD=1"
)
call :free_gb
call :say Free disk space for the helper: %FREEGB% GB.
if %FREEGB% LSS %MIN_FREE_GB% (
    if defined KEEP_OLD (
        call :say Not enough disk space to update: %FREEGB% GB free, at least %MIN_FREE_GB% GB needed. The update is skipped; the helper goes on with the version it has.
        goto :skip_update
    )
    call :say Not enough disk space to install: %FREEGB% GB free, at least %MIN_FREE_GB% GB needed. Make room and start the installer again.
    goto :error
)
rem ---- The program's environment -----------------------------------------
set "VENV=%APP%\venv"
rem v1.0.33: a helper that found a part of itself broken asks for it to be
rem built again: repair.flag in %HOME_DIR%, one part per line (main,
rem roformer, ocr). The environment goes and is made anew below.
if exist "%HOME_DIR%\repair.flag" findstr /x /i /c:"main" "%HOME_DIR%\repair.flag" >nul 2>nul && call :repair_env "%VENV%"
if exist "%VENV%\Scripts\python.exe" (
    %PYCMD% "%APP%\tools\setup_check.py" --same-python "%VENV%" >nul 2>nul || call :renew "%VENV%"
)
if not exist "%VENV%\Scripts\python.exe" %TEE% %PYCMD% -m venv "%VENV%"
if not exist "%VENV%\Scripts\python.exe" goto :error
%TEE% "%VENV%\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :error
rem v1.0.103: PyTorch below 2.9 - torchaudio 2.9 removed the MMS forced aligner the program uses, and WhisperX pins torch 2.8
if defined CUDA %TEE% "%VENV%\Scripts\python.exe" -m pip install "torch<2.9" "torchaudio<2.9" --index-url https://download.pytorch.org/whl/cu126 || call :say Note: installing PyTorch for the card failed; the helper computes on the processor.
rem v1.0.216: cuDNN 9.1 - the newest failed on the GTX 1650 of Pav for the
rem readers (CUDNN_BACKEND_API_FAILED); Whisper takes any cuDNN 9
set "ORT_CARD=1.22.0"
if defined CUDA %TEE% "%VENV%\Scripts\python.exe" -m pip install nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.1.0.70" || call :say Note: installing the CUDA libraries for Whisper failed; Whisper then listens on the processor.
%TEE% "%VENV%\Scripts\python.exe" -m pip install -r "%APP%\requirements.txt"
if errorlevel 1 goto :error
rem v1.0.23 (B652): WhisperX, the forced aligner, as on the laptop - and
rem first, as there: it pins its PyTorch, and Demucs is content with it.
%TEE% "%VENV%\Scripts\python.exe" -m pip install whisperx "torch<2.9" "torchaudio<2.9" %TORCHIDX% || call :say Note: installing WhisperX failed; this helper then takes no rounds that lay the text on the voice.
%TEE% "%VENV%\Scripts\python.exe" -m pip install -U "demucs>=4.1" %TORCHIDX% || call :say Note: installing Demucs failed.
rem v1.0.33: PyAV 19 no longer takes what faster-whisper asks of it
rem (metadata_errors): every transcription failed on BarWin10.
%TEE% "%VENV%\Scripts\python.exe" -m pip install "av>=11,<19" || call :say Note: installing a fitting PyAV failed; Whisper may not read audio.
call :torch_check "%VENV%"

rem ---- The Roformer environment ---------------------------------------------
set "SEPENV=%APP%\venv_separator"
if exist "%HOME_DIR%\repair.flag" findstr /x /i /c:"roformer" "%HOME_DIR%\repair.flag" >nul 2>nul && call :repair_env "%SEPENV%"
rem v1.0.31: a computer with little room keeps Roformer off with the file
rem no_roformer.txt in %HOME_DIR%; what was installed goes (the program
rem folder on the share holds none of it: robocopy leaves both alone).
if exist "%HOME_DIR%\no_roformer.txt" (
    call :say Roformer is skipped: no_roformer.txt is in %HOME_DIR%.
    if exist "%SEPENV%" rd /s /q "%SEPENV%" >nul 2>nul
    if exist "%APP%\models\audio_separator" rd /s /q "%APP%\models\audio_separator" >nul 2>nul
    goto :after_roformer
)
call :free_gb
if not exist "%SEPENV%\Scripts\python.exe" if %FREEGB% LSS %ROFORMER_FREE_GB% (
    call :say Roformer is skipped for now: %FREEGB% GB free, %ROFORMER_FREE_GB% GB needed for it and its models.
    goto :after_roformer
)
if exist "%SEPENV%\Scripts\python.exe" (
    %PYCMD% "%APP%\tools\setup_check.py" --same-python "%SEPENV%" >nul 2>nul || call :renew "%SEPENV%"
)
if not exist "%SEPENV%\Scripts\python.exe" %TEE% %PYCMD% -m venv "%SEPENV%"
if not exist "%SEPENV%\Scripts\python.exe" (
    call :say Note: the Roformer environment could not be made; the helper then does only Demucs rounds.
    goto :after_roformer
)
%TEE% "%SEPENV%\Scripts\python.exe" -m pip install --upgrade pip
if defined CUDA %TEE% "%SEPENV%\Scripts\python.exe" -m pip install torch --index-url https://download.pytorch.org/whl/cu126 || call :say Note: PyTorch for the card in the Roformer environment failed.
rem v1.0.24 (B654): the processor's onnxruntime, also with a card. The [gpu]
rem extra brings onnxruntime-gpu, built for another CUDA than the card's
rem PyTorch, and it is only for the .onnx models, which we do not use: the
rem Roformer models run on PyTorch, on the card. What an older helper has
rem of onnxruntime-gpu goes.
set "SEPKIND=cpu"
"%SEPENV%\Scripts\python.exe" -m pip show onnxruntime-gpu >nul 2>nul && "%SEPENV%\Scripts\python.exe" -m pip uninstall -y onnxruntime-gpu >> "%LOG%" 2>&1 && set "ORT_AGAIN=1"
%TEE% "%SEPENV%\Scripts\python.exe" -m pip install --upgrade "audio-separator[%SEPKIND%]" audioread "librosa>=0.10,<1" %TORCHIDX% || (
    call :say Note: installing audio-separator failed; the helper then does only Demucs rounds.
    goto :after_roformer
)
rem Both packages are the module onnxruntime: the one that went took files of
rem the other with it.
if defined ORT_AGAIN %TEE% "%SEPENV%\Scripts\python.exe" -m pip install --force-reinstall --no-deps onnxruntime
call :torch_check "%SEPENV%"
rem v1.0.257 (the owner: "Bij een update niet iedere keer de langdurige
rem test doen"): the trial separation (20-80 s) only when something of the
rem separation changed - its packages, the script, the model, or the model
rem file is missing. What was tried last stands in selftest_ok.txt.
set "SEPMODEL=model_bs_roformer_ep_317_sdr_12.9755.ckpt"
"%SEPENV%\Scripts\python.exe" -m pip freeze > "%HOME_DIR%\selftest_now.txt" 2>nul
>> "%HOME_DIR%\selftest_now.txt" echo model %SEPMODEL%
type "%APP%\tools\roformer_separate.py" >> "%HOME_DIR%\selftest_now.txt" 2>nul
if exist "%HOME_DIR%\selftest_ok.txt" if exist "%APP%\models\audio_separator\%SEPMODEL%" fc /b "%HOME_DIR%\selftest_now.txt" "%HOME_DIR%\selftest_ok.txt" >nul 2>nul && (
    call :say [OK] Roformer unchanged since its last trial separation; not tried again.
    goto :after_roformer
)
del "%HOME_DIR%\selftest_ok.txt" >nul 2>nul
echo Trial separation of three seconds of tone; this also fetches the first model...
%TEE% "%SEPENV%\Scripts\python.exe" "%APP%\tools\roformer_separate.py" --selftest "%APP%\models\audio_separator" %SEPMODEL% && copy /y "%HOME_DIR%\selftest_now.txt" "%HOME_DIR%\selftest_ok.txt" >nul 2>nul || call :say Note: the trial separation with Roformer failed; see the message above.
:after_roformer

rem ---- The text reader for karaoke videos (v1.0.31) ---------------------------
rem Needed for the rounds that read a karaoke video (about 90 MB with OpenCV).
rem Left out with the file no_ocr.txt in %HOME_DIR%, and when the disk has
rem less than 4 GB free: a computer with little room is not filled up.
if exist "%HOME_DIR%\no_ocr.txt" (
    call :say The text reader is skipped: no_ocr.txt is in %HOME_DIR%.
    "%VENV%\Scripts\python.exe" -m pip show rapidocr-onnxruntime >nul 2>nul && "%VENV%\Scripts\python.exe" -m pip uninstall -y rapidocr-onnxruntime >> "%LOG%" 2>&1
    goto :after_ocr
)
if exist "%HOME_DIR%\repair.flag" findstr /x /i /c:"ocr" "%HOME_DIR%\repair.flag" >nul 2>nul && (
    call :say Repair: the text reader is installed again.
    "%VENV%\Scripts\python.exe" -m pip uninstall -y rapidocr-onnxruntime opencv-python onnxruntime >> "%LOG%" 2>&1
)
"%VENV%\Scripts\python.exe" -c "from rapidocr_onnxruntime import RapidOCR; RapidOCR()" >nul 2>nul && (
    call :say [OK] The text reader is there.
    goto :ocr_newer
)
%PYCMD% "%APP%\tools\setup_check.py" --free-gb "%HOME_DIR%" 4 >> "%LOG%" 2>&1
if errorlevel 1 (
    call :say Note: less than 4 GB free; the text reader is not installed, so this helper takes no rounds that read karaoke videos.
    goto :after_ocr
)
%TEE% "%VENV%\Scripts\python.exe" -m pip install rapidocr-onnxruntime || call :say Note: installing the text reader failed; this helper then takes no rounds that read karaoke videos.
:ocr_newer
rem v1.0.45 (E.3): the newest text reader beside it, for the experiment that
rem compares them; the program keeps using the one above until that says.
"%VENV%\Scripts\python.exe" -c "import rapidocr" >nul 2>nul || %TEE% "%VENV%\Scripts\python.exe" -m pip install "rapidocr>=3.4" || call :say Note: the newest text reader could not be installed; this helper does not take part in E.3.
rem v1.0.150 (E.13): PARSeq, built otherwise than rapid; v1.0.152 the standard reader
rem v1.0.152: Windows' own reader (v1.0.150) went again: it read 16 of 173 words
"%VENV%\Scripts\python.exe" -m pip show winocr >nul 2>nul && "%VENV%\Scripts\python.exe" -m pip uninstall -y winocr >nul 2>nul
rem v1.0.344 (28 December: a fresh install took onnxtr 0.10 with huggingface-hub 2, and WhisperX and transformers no longer loaded): with a hub they can use
"%VENV%\Scripts\python.exe" -c "import onnxtr; from importlib.metadata import version as v; raise SystemExit(v('huggingface-hub') >= '1')" >nul 2>nul || %TEE% "%VENV%\Scripts\python.exe" -m pip install "onnxtr[cpu]" "huggingface-hub<1.0" || call :say Note: PARSeq could not be installed; this helper does not take part in E.13.
rem v1.0.216 (the owner, 3 December: the text readers of K.6 on the card;
rem measured on Pav's GTX 1650 2.25x as fast with these versions): with a card
rem the readers' onnxruntime is the one of the card (it works without too);
rem both are the module onnxruntime, so the one of the processor goes first.
if not defined CUDA goto :after_ocr
"%VENV%\Scripts\python.exe" -m pip show onnxruntime-gpu 2>nul | findstr /x /c:"Version: %ORT_CARD%" >nul 2>nul && goto :after_ocr
"%VENV%\Scripts\python.exe" -m pip uninstall -y onnxruntime onnxruntime-gpu >> "%LOG%" 2>&1
%TEE% "%VENV%\Scripts\python.exe" -m pip install --no-deps "onnxruntime-gpu==%ORT_CARD%" || (
    call :say Note: the readers on the card could not be installed; they read on the processor.
    %TEE% "%VENV%\Scripts\python.exe" -m pip install --force-reinstall --no-deps onnxruntime
)
%TEE% "%VENV%\Scripts\python.exe" -m pip install nvidia-cuda-runtime-cu12 nvidia-cufft-cu12 nvidia-curand-cu12 || call :say Note: a CUDA library for the readers on the card failed.
:after_ocr

rem ---- What this computer will do -------------------------------------------
echo.
echo Checking the card and the lanes...
%TEE% "%VENV%\Scripts\python.exe" "%APP%\tools\helper.py" --check
rem v1.0.23 (B648): the Whisper model of the rounds now, not at the first
rem round; B652: and the forced aligner's models.
%TEE% "%VENV%\Scripts\python.exe" "%APP%\tools\helper.py" --prefetch-whisper
>> "%LOG%" echo.
>> "%LOG%" echo ---- pip check / pip list ----
"%VENV%\Scripts\python.exe" -m pip check >> "%LOG%" 2>&1
"%VENV%\Scripts\python.exe" -m pip list >> "%LOG%" 2>&1

rem ---- The start file, the shortcut, the version ---------------------------
rem v1.0.24 (B653): the shortcut starts pythonw with helper.py --start - the
rem window at once, no console; helper_start.bat stays as the way in by hand
rem (and the one a computer without Qt falls back on).
copy /y "%APP%\helper\helper_start.bat" "%HOME_DIR%\helper_start.bat" >nul
set "PYW=%APP%\venv\Scripts\pythonw.exe"
if not exist "%PYW%" set "PYW=%APP%\venv\Scripts\python.exe"
if not exist "%REC%" type nul > "%REC%"
rem v1.0.121: the web site's copy is no address of the laptop
if not defined FROM_WEB > "%HOME_DIR%\share.txt" echo %SHARE%
powershell -NoProfile -Command "$d=[Environment]::GetFolderPath('Desktop');$old=Join-Path $d 'KaraokeTool hulp.lnk';if(Test-Path $old){Remove-Item $old};$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'KaraokeTool helper.lnk'));$s.TargetPath='%PYW%';$s.Arguments='\"%APP%\tools\helper.py\" --start';$s.WorkingDirectory='%HOME_DIR%';$s.IconLocation='%APP%\assets\icons\karaoketool.ico,0';$s.WindowStyle=1;$s.Save()" >> "%LOG%" 2>&1
rem The old folder goes when nothing holds it (its window may still be open;
rem then helper_start.bat tries again at every start).
if exist "%OLD_HOME%" rd /s /q "%OLD_HOME%" >nul 2>nul
"%VENV%\Scripts\python.exe" "%APP%\tools\helper.py" --installed %HELPER_VERSION%
call :say Helper %HELPER_VERSION% installed.
echo.
echo ============================================
echo  Helper %HELPER_VERSION% installed; it starts now.
echo  Later you start it with "KaraokeTool helper" on the desktop.
echo ============================================
echo Everything above is also in %LOG%
echo and on the laptop in %SHARE%\logs\helpers\%HOST%.
call :mirror
del "%HOME_DIR%\reinstall.flag" >nul 2>nul
del "%HOME_DIR%\repair.flag" >nul 2>nul
del "%HOME_DIR%\installing.lock" >nul 2>nul
start "" "%PYW%" "%APP%\tools\helper.py" --start
if not defined UPDATE timeout /t 15 >nul
exit /b 0

:skip_update
rem v1.0.105: no room for the update: the helper starts again as it was
call :mirror
del "%HOME_DIR%\installing.lock" >nul 2>nul
if exist "%APP%\venv\Scripts\pythonw.exe" (
    start "" "%APP%\venv\Scripts\pythonw.exe" "%APP%\tools\helper.py" --start
) else if exist "%HOME_DIR%\helper_start.bat" start "KaraokeTool helper" cmd /c ""%HOME_DIR%\helper_start.bat""
exit /b 0

:error
echo.
echo ============================================
echo  INSTALLATION FAILED
echo ============================================
>> "%LOG%" echo INSTALLATION FAILED
echo Everything above is also in %LOG%
call :mirror
del "%HOME_DIR%\installing.lock" >nul 2>nul
if not defined UPDATE (
    pause
    exit /b 1
)
rem Updating by itself: try again in ten minutes (the share may be away).
rem v1.0.291: with "keep awake" ticked the computer stays awake meanwhile
if exist "%HOME_DIR%\keep_awake.flag" if exist "%HOME_DIR%\keep_awake_update.ps1" start "" /b powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "%HOME_DIR%\keep_awake_update.ps1" -Signal KaraokeToolHelperAwake -Minutes 30
echo Trying again in ten minutes.
timeout /t 600 /nobreak >nul
if exist "%APP%\venv\Scripts\pythonw.exe" (
    start "" "%APP%\venv\Scripts\pythonw.exe" "%APP%\tools\helper.py" --start
) else if exist "%HOME_DIR%\helper_start.bat" start "KaraokeTool helper" cmd /c ""%HOME_DIR%\helper_start.bat""
exit /b 1

rem ---- Can PyTorch load? (v1.0.23, B649) ------------------------------------
rem On Probook every package was installed, yet torch stopped on c10.dll:
rem Microsoft's Visual C++ runtime was missing, and then too old. Then
rem winget brings it up to date - for the whole computer, so Windows may
rem ask for permission - and torch is tried again.
:torch_check
"%~1\Scripts\python.exe" -c "import torch" >nul 2>nul
if errorlevel 1 goto :torch_broken
call :say [OK] PyTorch loads in %~nx1.
exit /b 0
:torch_broken
>> "%LOG%" echo ---- import torch in %~1 ----
"%~1\Scripts\python.exe" -c "import torch" >> "%LOG%" 2>&1
%PYCMD% "%APP%\tools\setup_check.py" --vc-runtime >> "%LOG%" 2>&1
if errorlevel 1 goto :torch_vc
call :say Note: PyTorch does not load in %~nx1, although the Visual C++ package is complete; the message is in %LOG%.
exit /b 1
:torch_vc
call :vc_update
"%~1\Scripts\python.exe" -c "import torch" >nul 2>nul
if errorlevel 1 goto :torch_still
call :say [OK] PyTorch loads in %~nx1 now.
exit /b 0
:torch_still
call :say Note: PyTorch still does not load in %~nx1. Install Microsoft's Visual C++ package x64 by hand, https://aka.ms/vs/17/release/vc_redist.x64.exe, and run this file again.
exit /b 1

rem Once per installation: upgrade what winget knows, install (again)
rem when files are still missing.
:vc_update
if defined VCDONE exit /b 0
set "VCDONE=1"
call :say Microsoft's Visual C++ package is missing or too old; winget updates it. Windows may ask for permission.
winget list -e --id Microsoft.VCRedist.2015+.x64 >nul 2>nul
if errorlevel 1 goto :vc_install
%TEE% winget upgrade -e --id Microsoft.VCRedist.2015+.x64 --silent --accept-source-agreements --accept-package-agreements
%PYCMD% "%APP%\tools\setup_check.py" --vc-runtime >nul 2>nul
if not errorlevel 1 exit /b 0
:vc_install
%TEE% winget install -e --id Microsoft.VCRedist.2015+.x64 --silent --force --accept-source-agreements --accept-package-agreements
exit /b 0

rem ---- A helper that still runs here stops (v1.0.42, B720) -----------------------
:stop_running_helper
set "HPID="
if exist "%HOME_DIR%\helper.pid" set /p HPID=<"%HOME_DIR%\helper.pid"
if not defined HPID exit /b 0
tasklist /FI "PID eq %HPID%" 2>nul | find "%HPID%" >nul || exit /b 0
call :say A helper still runs here; it is asked to stop first.
> "%HOME_DIR%\stop_now.flag" echo %DATE% %TIME%
set "WAITED=0"
:stop_running_helper_wait
timeout /t 2 /nobreak >nul
tasklist /FI "PID eq %HPID%" 2>nul | find "%HPID%" >nul || goto :stop_running_helper_done
set /a WAITED+=1
if %WAITED% LSS 90 goto :stop_running_helper_wait
call :say Note: the helper did not stop within three minutes; installing anyway.
:stop_running_helper_done
del "%HOME_DIR%\stop_now.flag" >nul 2>nul
exit /b 0

rem ---- What the helper installed itself, written down (v1.0.24, B655) --------
:record
findstr /x /i /c:"%~1" "%REC%" >nul 2>nul || >> "%REC%" echo %~1
exit /b 0

rem v1.0.75: what was on this computer before the helper came - it stays
rem when the helper goes. Only written when the helper did not install
rem it itself before.
:record_present
findstr /x /i /c:"%~1" "%REC%" >nul 2>nul && exit /b 0
findstr /x /i /c:"present %~1" "%REC%" >nul 2>nul || >> "%REC%" echo present %~1
exit /b 0

rem ---- The helper off this computer (v1.0.24, B655) ----------------------------
rem install_helper.bat /remove: as "Helper verwijderen" in its window. With
rem its Python the helper does it itself (a running one is asked to stop
rem first); without, at least its folder and the shortcut go.
:remove_helper
echo This takes the KaraokeTool helper off this computer: its folder, the
echo shortcut, the downloaded models, and ffmpeg and Python 3.13 if the
echo helper installed them itself. The logs on the laptop stay.
choice /C YN /M "Remove the helper [Y/N]"
if errorlevel 2 exit /b 0
if exist "%APP%\venv\Scripts\python.exe" "%APP%\venv\Scripts\python.exe" "%APP%\tools\helper.py" --remove && exit /b 0
powershell -NoProfile -Command "$d=[Environment]::GetFolderPath('Desktop');foreach($n in 'KaraokeTool helper.lnk','KaraokeTool hulp.lnk'){$p=Join-Path $d $n;if(Test-Path $p){Remove-Item $p}}" >nul 2>nul
rd /s /q "%HOME_DIR%" >nul 2>nul
if exist "%HOME_DIR%" echo Could not remove all of %HOME_DIR%; remove that folder by hand.
exit /b 0

rem ---- An environment made with another Python goes ---------------------------
:repair_env
rem v1.0.33: an environment built again on the helper's own request. The
rem helper may still be closing: a few tries before giving up.
call :say Repair: %~1 is built again.
set "TRIES=0"
:repair_env_again
if not exist "%~1" exit /b 0
rd /s /q "%~1" >nul 2>nul
if not exist "%~1" exit /b 0
set /a TRIES+=1
if %TRIES% GEQ 12 (
    call :say Note: %~1 is still in use and could not be removed.
    exit /b 1
)
timeout /t 5 /nobreak >nul
goto :repair_env_again

:renew
%PYCMD% "%APP%\tools\setup_check.py" --python-of "%~1" > "%HOME_DIR%\logs\python_of_env.txt" 2>nul
set /p OLDPY=<"%HOME_DIR%\logs\python_of_env.txt"
call :say Environment %~1 was made with Python %OLDPY%; it is made again with %PYVER%.
rd /s /q "%~1" >nul 2>nul
exit /b 0

rem ---- The logs onto the laptop, in KaraokeTool\logs\helpers\<computer> ----
rem (v1.0.21; newer files only, the share may be away)
:mirror
rem v1.0.286 (the owner: the logs of the helpers, to look into): from the
rem web, the installation's log goes to the web site (the program fetches
rem it), also when the installation failed before the helper ran
if defined FROM_WEB if exist "%HOME_DIR%\relay.json" powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0send_log.ps1" -Config "%HOME_DIR%\relay.json" -Log "%LOG%" -Computer "%HOST%" >nul 2>nul
if defined FROM_WEB exit /b 0
if not exist "%SHARE%\KaraokeTool.py" exit /b 0
robocopy "%HOME_DIR%\logs" "%SHARE%\logs\helpers\%HOST%" /E /XO /R:1 /W:1 /NFL /NDL /NJH /NJS /NP >nul 2>nul
exit /b 0

rem ---- Free space on the helper's drive, whole GB, in FREEGB ------------------
:free_gb
set "FREEGB=0"
for /f "delims=" %%F in ('powershell -NoProfile -Command "[math]::Floor((Get-PSDrive -Name '%LOCALAPPDATA:~0,1%').Free/1GB)" 2^>nul') do set "FREEGB=%%F"
if "%FREEGB%"=="" set "FREEGB=0"
rem An answer that is no number (PowerShell missing) counts as plenty: the
rem check may never stop an install it cannot judge.
echo %FREEGB%| findstr /r "^[0-9][0-9]*$" >nul || set "FREEGB=999"
if "%FREEGB%"=="0" (
    powershell -NoProfile -Command "exit 0" >nul 2>nul || set "FREEGB=999"
)
exit /b 0

rem ---- v1.0.121: a place that holds the program of this version -------------
:try_source
if defined SHARE exit /b 0
if /i "%~1"=="%WEB_SRC%" exit /b 0
if not exist "%~1\KaraokeTool.py" exit /b 0
findstr /c:"HELPER_VERSION = \"%HELPER_VERSION%\"" "%~1\modules\__init__.py" >nul 2>nul || exit /b 0
set "SHARE=%~1"
exit /b 0

:try_web
if defined SHARE exit /b 0
if not exist "%WEB_SRC%\KaraokeTool.py" exit /b 0
findstr /c:"HELPER_VERSION = \"%HELPER_VERSION%\"" "%WEB_SRC%\modules\__init__.py" >nul 2>nul || exit /b 0
set "SHARE=%WEB_SRC%"
set "FROM_WEB=1"
exit /b 0

rem ---- A line on the screen and in the log -------------------------------
:say
echo(%*
>> "%LOG%" echo(%*
exit /b 0
