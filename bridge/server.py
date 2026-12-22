"""Cygwah's ears: offline speech-to-text and file reading, plus it serves the chat page.

Runs with voice-tools' Python (which already has torch + transformers) and
reuses the Whisper-small weights Seed-VC downloaded into voice-tools/models.
voice-tools' privacy module is imported first and locked, so no connection
can leave this PC. Nothing in the voice-tools folder is changed.

    C:\\cybta\\voice-tools\\.venv\\Scripts\\python.exe bridge\\server.py

Page:  http://127.0.0.1:5002/      (the microphone needs a real http page)
API:   GET  /api/ears              -> {"ready", "loading", "error"}
       POST /api/ears/transcribe   body: WAV audio -> {"text", "seconds"}
       POST /api/files/text?name=        a document -> {"text"}
       POST /api/files/transcribe?name=  an audio/video file -> {"text", "duration"}
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LCLAI = os.path.dirname(HERE)
VOICE_TOOLS = os.environ.get("VOICE_TOOLS", r"C:\cybta\voice-tools")
sys.path.insert(0, VOICE_TOOLS)

from voicetool import privacy  # noqa: E402  (first: sets HF_HOME, blocks the network)

privacy.lock()

import io  # noqa: E402
import socket  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import uvicorn  # noqa: E402
from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

import files  # noqa: E402  (bridge/files.py: documents and audio files)
import library  # noqa: E402  (bridge/library.py: the offline docs library)
import actions  # noqa: E402  (bridge/actions.py: files and commands in the workspace)

PORT = int(os.environ.get("CYGWAH_PORT", "5002"))   # override only for testing
UI_DIR = os.path.join(LCLAI, "ui")
WEIGHTS = os.path.join(VOICE_TOOLS, "models", "seed-vc", "whisper-small")
TOKENIZER = os.path.join(LCLAI, "models", "whisper-small-tokenizer")
SR = 16000
MAX_SECONDS = 30            # Whisper hears 30 s at a time
CPU_THREADS = 4             # leaves cores free for KoboldCpp
ALLOWED_ORIGINS = {f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"}


class Ears:
    """Loads Whisper in the background so the page is up right away."""

    def __init__(self):
        self.ready = False
        self.error = None
        self.lock = threading.Lock()
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        try:
            import torch
            from transformers import (GenerationConfig, WhisperFeatureExtractor,
                                      WhisperForConditionalGeneration, WhisperTokenizer)
            from transformers.utils import logging as hf_logging
            hf_logging.set_verbosity_error()   # hides harmless generate() warnings
            hf_logging.disable_progress_bar()
            torch.set_num_threads(CPU_THREADS)
            t0 = time.time()
            self.torch = torch
            self.features = WhisperFeatureExtractor.from_pretrained(TOKENIZER)
            self.tokenizer = WhisperTokenizer.from_pretrained(TOKENIZER)
            self.model = WhisperForConditionalGeneration.from_pretrained(WEIGHTS).eval()
            self.model.generation_config = GenerationConfig.from_pretrained(TOKENIZER)
            self.ready = True
            print(f"Whisper-small ready on the CPU ({time.time() - t0:.1f} s).", flush=True)
        except Exception as e:  # shown in the page's mic tooltip
            self.error = f"{type(e).__name__}: {e}"
            print("Could not load Whisper:", self.error, flush=True)

    def transcribe(self, audio: np.ndarray) -> str:
        # Whisper invents words ("Thank you.") on silence, so skip near-silent clips.
        if audio.size < SR * 0.3 or float(np.sqrt(np.mean(audio ** 2))) < 0.004:
            return ""
        inp = self.features(audio, sampling_rate=SR, return_tensors="pt", return_attention_mask=True)
        with self.lock, self.torch.inference_mode():
            ids = self.model.generate(inp.input_features, attention_mask=inp.attention_mask,
                                      language="en", task="transcribe", max_new_tokens=220)
        text = self.tokenizer.batch_decode(ids, skip_special_tokens=True)[0].strip()
        return "" if text.lower().strip(" .!") in HALLUCINATIONS else text


# What Whisper tends to "hear" in noise, hum or music rather than speech.
HALLUCINATIONS = {"you", "thanks for watching", "thank you for watching",
                  "please subscribe", "bye", "the end"}


ears = Ears()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/api/ears")
def status():
    return {"ready": ears.ready, "loading": not ears.ready and not ears.error, "error": ears.error}


@app.post("/api/ears/transcribe")
async def transcribe(request: Request):
    # Only our own page may send audio (stops other websites from using it).
    _guard(request)
    if not ears.ready:
        raise HTTPException(503, ears.error or "Speech recognition is still loading.")
    body = await request.body()
    if len(body) > 4 * 1024 * 1024:
        raise HTTPException(413, "Recording too long.")
    try:
        audio, sr = sf.read(io.BytesIO(body), dtype="float32", always_2d=True)
    except Exception:
        raise HTTPException(400, "Could not read the recording.")
    audio = audio.mean(axis=1)
    if sr != SR:
        import librosa
        audio = librosa.resample(audio, orig_sr=sr, target_sr=SR)
    audio = audio[: SR * MAX_SECONDS]
    t0 = time.time()
    text = await run_in_thread(ears.transcribe, audio)
    return {"text": text, "seconds": round(time.time() - t0, 2)}


def _guard(request: Request):
    if request.headers.get("origin") not in ALLOWED_ORIGINS:
        raise HTTPException(403, "Only the Cygwah page can use this.")


async def _upload(request: Request, limit_mb: int) -> tuple[str, bytes]:
    _guard(request)
    name = request.query_params.get("name", "file")
    body = await request.body()
    if len(body) > limit_mb * 1024 * 1024:
        raise HTTPException(413, f"That file is over {limit_mb} MB.")
    return name, body


@app.post("/api/files/text")
async def file_text(request: Request):
    """A document (PDF, DOCX, PPTX, text or code) -> its text."""
    name, body = await _upload(request, 40)
    try:
        text = await run_in_thread(files.extract_text, name, body)
    except files.FileError as e:
        raise HTTPException(422, str(e))
    return {"text": text}


@app.post("/api/files/transcribe")
async def file_transcribe(request: Request):
    """An audio or video file -> what's said in it (Whisper, 30 s at a time)."""
    name, body = await _upload(request, 200)
    if not ears.ready:
        raise HTTPException(503, ears.error or "Speech recognition is still loading.")
    t0 = time.time()
    try:
        audio = await run_in_thread(files.decode_audio, name, body)
    except files.FileError as e:
        raise HTTPException(422, str(e))
    step = SR * MAX_SECONDS
    parts = []
    for i in range(0, len(audio), step):
        t = await run_in_thread(ears.transcribe, audio[i:i + step])
        if t:
            parts.append(t)
    return {"text": " ".join(parts), "duration": round(len(audio) / SR, 1),
            "seconds": round(time.time() - t0, 1)}


@app.get("/api/docs/search")
async def docs_search(q: str, max: int = 4000):
    """The best-matching sections of the offline docs (MDN, TypeScript, Tailwind)."""
    if not library.ready():
        return {"ready": False, "results": []}
    results = await run_in_thread(library.search, q[:2000], min(max, 12000))
    return {"ready": True, "results": results}


# ---------- Actions (bridge/actions.py) ----------
# The page reads the key below with a same-origin GET (other websites can't read the
# answer), then sends it with every action. The page asks you before writes, deletes
# and commands; this server enforces the workspace lock either way.
@app.get("/api/actions/info")
def actions_info():
    return {"workspace": actions.WORKSPACE, "token": actions.TOKEN, "running": actions.running()}


def _token(request: Request):
    if request.headers.get("x-cygwah-token") != actions.TOKEN:
        raise HTTPException(403, "Missing or wrong action key: reload the Cygwah page.")


def _act_guard(request: Request):
    _guard(request)          # POSTs: our page's origin, and the key
    _token(request)


async def _act(request: Request, fn, *keys):
    _act_guard(request)
    body = await request.json()
    try:
        return await run_in_thread(lambda: fn(*(body.get(k, "") for k in keys)))
    except actions.ActionError as e:
        raise HTTPException(422, str(e))
    except OSError as e:
        raise HTTPException(422, f"{type(e).__name__}: {e.strerror or e}")


@app.post("/api/actions/list")
async def act_list(request: Request):
    return {"text": await _act(request, actions.list_dir, "path")}


@app.post("/api/actions/read")
async def act_read(request: Request):
    return {"text": await _act(request, actions.read_file, "path")}


@app.post("/api/actions/write")
async def act_write(request: Request):
    return await _act(request, actions.write_file, "path", "content")


@app.post("/api/actions/delete")
async def act_delete(request: Request):
    return await _act(request, actions.delete_path, "path")


@app.post("/api/actions/run")
async def act_run(request: Request):
    return await _act(request, lambda cmd, cwd: actions.run(cmd, cwd or "."), "cmd", "cwd")


@app.get("/api/actions/job/{job_id}")
def act_job(job_id: str, request: Request, since: int = 0):
    _token(request)          # a same-origin GET carries no Origin header
    try:
        return actions.job(job_id).view(since)
    except actions.ActionError as e:
        raise HTTPException(404, str(e))


@app.post("/api/actions/stop/{job_id}")
def act_stop(job_id: str, request: Request):
    _act_guard(request)
    try:
        actions.job(job_id).stop()
    except actions.ActionError as e:
        raise HTTPException(404, str(e))
    return {"stopped": job_id}


async def run_in_thread(fn, *args):
    import anyio
    return await anyio.to_thread.run_sync(fn, *args)


app.mount("/", StaticFiles(directory=UI_DIR, html=True), name="ui")


def port_busy(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


if __name__ == "__main__":
    if port_busy(PORT):
        print(f"Cygwah's ears are already running at http://127.0.0.1:{PORT}/")
        sys.exit(0)
    print(f"Cygwah page + speech-to-text at http://127.0.0.1:{PORT}/  (close this window to stop)")
    import atexit
    atexit.register(actions.stop_all)       # dev servers Cygwah started stop with the ears
    print(f"Actions workspace: {actions.WORKSPACE}")
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
