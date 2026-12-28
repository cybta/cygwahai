#!/bin/sh
# Downloads everything Cygwah needs on a Mac (Apple silicon) that isn't in git.
# Run once, online:  ./setup-mac.sh     (~10 GB: both models, speech, docs, Python packages)
# Anything already there is skipped, so it's safe to run again; a broken download resumes.
# Needs: Python 3 and Node 22+ (code checking). FFmpeg is optional (audio and video files).
set -e
cd "$(dirname "$0")"

[ "$(uname -s)-$(uname -m)" = "Darwin-arm64" ] || { echo "This script is for Apple silicon Macs. On Windows use setup.ps1."; exit 1; }
command -v python3 >/dev/null || { echo "Python 3 is needed (brew install python)."; exit 1; }

KOBOLD_VERSION=v1.127.1
HF=https://huggingface.co

# get URL DEST [SHA256]
get() {
    if [ -f "$2" ]; then echo "  have   $2"; return; fi
    echo "  get    $2 ..."
    mkdir -p "$(dirname "$2")"
    curl -L --fail -sS --retry 20 --retry-delay 5 -C - -o "$2.part" "$1"
    if [ -n "$3" ]; then
        echo "$3  $2.part" | shasum -a 256 -c - >/dev/null || { rm -f "$2.part"; echo "Damaged download: $2. Run this again."; exit 1; }
    fi
    mv "$2.part" "$2"
}

echo "KoboldCpp (runs the models)"
get "https://github.com/LostRuins/koboldcpp/releases/download/$KOBOLD_VERSION/koboldcpp-mac-arm64" koboldcpp-mac-arm64 \
    66ef6d9cede102255de488bbf67fc4f785c3f2907cce7560476898abd69606f1
chmod +x koboldcpp-mac-arm64

echo "Models"
VL="$HF/mradermacher/Huihui-Qwen3-VL-4B-Instruct-abliterated-GGUF/resolve/main/Huihui-Qwen3-VL-4B-Instruct-abliterated"
get "$VL.Q4_K_M.gguf" models/Qwen3-VL-4B-Instruct-abliterated.Q4_K_M.gguf \
    20d58872549c13f5476622d2385027e1b346298558822eca8aa33cb8846d5765
get "$VL.mmproj-Q8_0.gguf" models/Qwen3-VL-4B-Instruct-abliterated.mmproj-Q8_0.gguf \
    cd4503cef5b48c55da5f04edd06e88f3c10344129f19bd9ebffdab32d0590a02
get "$HF/unsloth/Qwen3.5-9B-GGUF/resolve/main/Qwen3.5-9B-Q4_K_M.gguf" models/Qwen3.5-9B-Q4_K_M.gguf \
    03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8

echo "Speech-to-text (Whisper small)"
for f in tokenizer.json vocab.json merges.txt normalizer.json added_tokens.json \
         special_tokens_map.json tokenizer_config.json generation_config.json preprocessor_config.json; do
    get "$HF/openai/whisper-small/resolve/main/$f" "models/whisper-small-tokenizer/$f"
done
for f in config.json model.safetensors; do
    get "$HF/openai/whisper-small/resolve/main/$f" "models/whisper-small/$f"
done

echo "Python packages into .venv"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/pip install -q --disable-pip-version-check --timeout 60 --retries 10 \
    torch transformers fastapi uvicorn numpy soundfile librosa
[ -d bridge/vendor/pypdf ] || .venv/bin/pip install -q --disable-pip-version-check --no-deps --target bridge/vendor pypdf

echo "Docs library (MDN, TypeScript, Tailwind, Godot; about 10 minutes)"
if [ -f docs/library.db ]; then
    echo "  have   docs/library.db (to refresh: delete it and run this again)"
else
    python3 -I docs/fetch_docs.py
    python3 -I docs/build_index.py
fi

command -v node >/dev/null || echo "WARNING: Node.js not found: code checking is off."
command -v ffmpeg >/dev/null || echo "WARNING: FFmpeg not found: audio and video files cannot be transcribed."
printf '\nDone. Start Cygwah with ./start-mac.sh\n'
