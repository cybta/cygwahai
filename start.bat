@echo off
rem Starts Cygwah (nickname: Don Cygwah):
rem   1. "ears" (bridge\server.py): speech-to-text, file reading (PDF/DOCX/PPTX/audio),
rem      the offline docs library, and the chat page at http://127.0.0.1:5002.
rem      Runs with voice-tools' Python and reuses its Whisper model. Minimized window.
rem   2. KoboldCpp with the model (this window).
rem The page shows "Offline" until the model finishes loading, then turns green.
rem The classic Kobold UI is still at http://localhost:5001
rem
rem   start.bat         everyday Cygwah: Qwen3-VL-4B abliterated, sees images, fast.
rem   start.bat coder   (or start-coder.bat) coding Cygwah: Qwen3-Coder-30B-A3B. Much
rem                     better at code, can't see images, runs mostly on the CPU from RAM
rem                     (needs ~16 GB free RAM: close big programs first).
rem
rem Everyday model notes: its image reader (MMPROJ) runs on the CPU (--mmprojcpu) to save
rem video memory. 28 GPU layers and not 99: Windows already uses ~770 MB of the 970's 4 GB
rem and the card's last 0.5 GB is slow; full offload overflowed and the GPU timed out
rem ("CUDA error: the launch timed out"). If that error comes back, lower it to 26.
rem To use the older text-only model, swap in the commented MODEL line and remove MMPROJ.
cd /d "%~dp0"
set "VT_PY=C:\cybta\voice-tools\.venv\Scripts\python.exe"

if /i "%~1"=="coder" (
  rem Coder notes: a mixture-of-experts model (30B total, ~3B used per word). --moecpu
  rem keeps all 48 layers' experts in RAM on the CPU; the rest goes on the GPU. Its
  rem memory per word is small, so it gets a context twice as big (8192).
  set "KOBOLD_ARGS=--model models\Qwen3-Coder-30B-A3B-Instruct-IQ4_XS.gguf --usecublas --gpulayers 99 --moecpu 48 --threads 5 --batchsize 256 --contextsize 8192 --defaultgenamt 900"
) else (
  rem set "KOBOLD_ARGS=--model models\Qwen3-4B-Instruct-2507-abliterated.Q4_K_M.gguf --usecublas --gpulayers 28 --batchsize 128 --contextsize 4096 --defaultgenamt 300"
  set "KOBOLD_ARGS=--model models\Qwen3-VL-4B-Instruct-abliterated.Q4_K_M.gguf --mmproj models\Qwen3-VL-4B-Instruct-abliterated.mmproj-Q8_0.gguf --mmprojcpu --usecublas --gpulayers 28 --batchsize 128 --contextsize 4096 --defaultgenamt 300"
)

rem Close an older ears window first, so the newest code always runs.
taskkill /fi "WINDOWTITLE eq Cygwah ears*" >nul 2>&1
taskkill /fi "WINDOWTITLE eq Don Cygwah ears*" >nul 2>&1
if exist "%VT_PY%" (
  start "Cygwah ears" /min "%VT_PY%" "%~dp0bridge\server.py"
  timeout /t 3 /nobreak >nul
  start "" "http://127.0.0.1:5002/"
) else (
  echo voice-tools not found: voice input, PDF/audio files and the docs library are off.
  start "" "%~dp0ui\index.html"
)
koboldcpp.exe %KOBOLD_ARGS% --port 5001
pause
