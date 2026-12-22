@echo off
rem Starts Cygwah (nickname: Don Cygwah):
rem   1. "ears" (bridge\server.py): the chat page at http://127.0.0.1:5002, speech-to-text,
rem      files, docs, Actions, study mode, chats and memory. Minimized window.
rem      Runs with voice-tools' Python and reuses its Whisper model.
rem   2. KoboldCpp with a model (this window), from a settings file in profiles\:
rem        start.bat          everyday: Qwen3-VL-4B abliterated, sees images, fast
rem        start.bat coder    (or start-coder.bat) coding: Qwen3-Coder-30B-A3B, ~16 GB RAM
rem      Switch models any time in the page: click the model name at the top.
rem Running this again replaces the running Cygwah (no need to close windows first).
rem
rem The settings files hold the model options (made with koboldcpp --exportconfig):
rem   everyday: --gpulayers 28 (Windows uses ~770 MB of the 970's 4 GB and its last 0.5 GB
rem   is slow; full offload caused "CUDA error: the launch timed out". Lower to 26 if it
rem   comes back), image reader on the CPU (--mmprojcpu), 4096 context.
rem   coder: experts in RAM on the CPU (--moecpu 48), the rest on the GPU, 8192 context.
rem   Both: --host 127.0.0.1 (KoboldCpp is reachable from this PC only; phones go through
rem   the ears server and its password), --admin (model switching), --singleinstance.
cd /d "%~dp0"
set "VT_PY=C:\cybta\voice-tools\.venv\Scripts\python.exe"
set "PROFILE=everyday"
if /i "%~1"=="coder" set "PROFILE=coder"

rem Close an older ears window first, so the newest code always runs.
taskkill /fi "WINDOWTITLE eq Cygwah ears*" >nul 2>&1
taskkill /fi "WINDOWTITLE eq Don Cygwah ears*" >nul 2>&1
if exist "%VT_PY%" (
  start "Cygwah ears" /min "%VT_PY%" "%~dp0bridge\server.py"
  timeout /t 3 /nobreak >nul
  start "" "http://127.0.0.1:5002/"
) else (
  echo voice-tools not found: voice input, PDF/audio files, the docs library, Actions and study mode are off.
  start "" "%~dp0ui\index.html"
)
koboldcpp.exe --config "profiles\%PROFILE%.kcpps"
pause
