# Downloads everything Cygwah needs that isn't in git (see .gitignore).
# Run once, online:      .\setup.ps1             everyday model (~3 GB) + docs + tools
#                        .\setup.ps1 -Coder      also the coding model (+15.3 GB)
#                        .\setup.ps1 -TextModel  also the older text-only model (+2.5 GB)
# Anything already there is skipped, so it's safe to run again.
# Needs: Windows 10/11, an NVIDIA GPU, voice-tools set up at C:\cybta\voice-tools
# (for voice input, PDF/audio files and the docs library), FFmpeg on PATH (audio files).
param([switch]$Coder, [switch]$TextModel)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$KoboldVersion = 'v1.127.1'
$VtPython = 'C:\cybta\voice-tools\.venv\Scripts\python.exe'
$HF = 'https://huggingface.co'

function Get-File($url, $dest, $what) {
    if (Test-Path $dest) { Write-Host "  have   $what"; return }
    Write-Host "  get    $what ..."
    New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
    curl.exe -L --fail -s -o "$dest.part" $url
    if ($LASTEXITCODE -ne 0) { Remove-Item "$dest.part" -EA 0; throw "Download failed: $url" }
    Move-Item "$dest.part" $dest
}

Write-Host 'KoboldCpp (runs the models)'
Get-File "https://github.com/LostRuins/koboldcpp/releases/download/$KoboldVersion/koboldcpp.exe" 'koboldcpp.exe' "koboldcpp.exe $KoboldVersion (690 MB)"

Write-Host 'Models'
$vl = "$HF/mradermacher/Huihui-Qwen3-VL-4B-Instruct-abliterated-GGUF/resolve/main/Huihui-Qwen3-VL-4B-Instruct-abliterated"
Get-File "$vl.Q4_K_M.gguf" 'models\Qwen3-VL-4B-Instruct-abliterated.Q4_K_M.gguf' 'everyday model, Qwen3-VL-4B abliterated (2.4 GB)'
Get-File "$vl.mmproj-Q8_0.gguf" 'models\Qwen3-VL-4B-Instruct-abliterated.mmproj-Q8_0.gguf' 'its image reader (433 MB)'
if ($Coder) {
    Get-File "$HF/unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF/resolve/main/Qwen3-Coder-30B-A3B-Instruct-IQ4_XS.gguf" `
        'models\Qwen3-Coder-30B-A3B-Instruct-IQ4_XS.gguf' 'coding model, Qwen3-Coder-30B-A3B (15.3 GB)'
}
if ($TextModel) {
    Get-File "$HF/mradermacher/Huihui-Qwen3-4B-Instruct-2507-abliterated-GGUF/resolve/main/Huihui-Qwen3-4B-Instruct-2507-abliterated.Q4_K_M.gguf" `
        'models\Qwen3-4B-Instruct-2507-abliterated.Q4_K_M.gguf' 'older text-only model (2.5 GB)'
}

Write-Host 'Speech-to-text tokenizer (the Whisper weights are reused from voice-tools)'
foreach ($f in 'tokenizer.json', 'vocab.json', 'merges.txt', 'normalizer.json', 'added_tokens.json',
               'special_tokens_map.json', 'tokenizer_config.json', 'generation_config.json', 'preprocessor_config.json') {
    Get-File "$HF/openai/whisper-small/resolve/main/$f" "models\whisper-small-tokenizer\$f" "whisper-small/$f"
}

if (-not (Test-Path $VtPython)) {
    Write-Warning "voice-tools not found at $VtPython. Skipping pypdf and the docs library; voice input, PDF/audio files and docs lookup will be off."
    exit 0
}

Write-Host 'pypdf (reads PDFs) into bridge\vendor'
if (Test-Path 'bridge\vendor\pypdf') { Write-Host '  have   pypdf' }
else { & $VtPython -m pip install --quiet --disable-pip-version-check --no-deps --target bridge\vendor pypdf }

Write-Host 'Docs library (MDN, TypeScript, Tailwind)'
if (Test-Path 'docs\library.db') { Write-Host '  have   docs\library.db (to refresh: delete it and run this again)' }
else {
    & $VtPython -I docs\fetch_docs.py
    & $VtPython -I docs\build_index.py
}

if (-not (Get-Command ffmpeg -EA 0)) { Write-Warning 'FFmpeg is not on PATH: audio and video files cannot be transcribed.' }
Write-Host "`nDone. Start Cygwah with start.bat (or start-coder.bat if you used -Coder)."
