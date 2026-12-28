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
HAS_VOICE_TOOLS = os.path.isdir(os.path.join(VOICE_TOOLS, "voicetool"))
if HAS_VOICE_TOOLS:
    sys.path.insert(0, VOICE_TOOLS)
    from voicetool import privacy  # noqa: E402  (first: sets HF_HOME, blocks the network)
    privacy.lock()
else:       # no voice-tools (e.g. on a Mac): no network lock, only keep Hugging Face offline
    os.environ["HF_HUB_OFFLINE"] = "1"

import io  # noqa: E402
import socket  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import uvicorn  # noqa: E402
from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

import network  # noqa: E402  (bridge/network.py: allowed devices on the home network)
import files  # noqa: E402  (bridge/files.py: documents and audio files)
import library  # noqa: E402  (bridge/library.py: the offline docs library)
import actions  # noqa: E402  (bridge/actions.py: files and commands in the workspace)
import sandbox  # noqa: E402  (bridge/sandbox.py: runs code snippets in a locked box)
import notebook  # noqa: E402  (bridge/notebook.py: what he learned in study mode)
import study  # noqa: E402  (bridge/study.py: study mode)
import store  # noqa: E402  (bridge/store.py: chats and memory on the PC)
import characters  # noqa: E402  (bridge/characters.py: story characters)
import voicetools  # noqa: E402  (bridge/voicetools.py: dialogue for voice-tools projects)
import screenshot  # noqa: E402  (bridge/screenshot.py: pictures of his running apps)

PORT = int(os.environ.get("CYGWAH_PORT", "5002"))   # override only for testing
UI_DIR = os.path.join(LCLAI, "ui")
WEIGHTS = (os.path.join(VOICE_TOOLS, "models", "seed-vc", "whisper-small") if HAS_VOICE_TOOLS
           else os.path.join(LCLAI, "models", "whisper-small"))
TOKENIZER = os.path.join(LCLAI, "models", "whisper-small-tokenizer")
SR = 16000
MAX_SECONDS = 30            # Whisper hears 30 s at a time
CPU_THREADS = 4             # leaves cores free for KoboldCpp
KOBOLD = "http://127.0.0.1:5001"
# The KoboldCpp paths the page uses; nothing else of KoboldCpp is reachable through here.
KOBOLD_PATHS = {"api/v1/model", "api/extra/true_max_context_length", "api/extra/version",
                "api/extra/perf", "api/extra/abort", "v1/chat/completions",
                "api/admin/list_options", "api/admin/reload_config"}     # model switch: this PC only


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


@app.middleware("http")
async def gate(request: Request, call_next):
    """Every request: this PC always; other devices only if allowed (bridge/network.py)."""
    ip = request.client.host if request.client else ""
    refused = await run_in_thread(network.check, ip, request.headers.get("authorization", ""))
    if refused:
        status, text = refused
        headers = {"WWW-Authenticate": 'Basic realm="Cygwah", charset="UTF-8"'} if status == 401 else None
        return PlainTextResponse(text, status_code=status, headers=headers)
    if network.is_remote(ip) and request.url.path.startswith("/api/actions/"):
        return JSONResponse({"detail": "Actions only work on the PC itself, not from other devices."}, status_code=403)
    return await call_next(request)


@app.get("/api/network")
def network_info(request: Request):
    return {"remote": network.is_remote(request.client.host if request.client else ""),
            "enabled": network.ENABLED,
            "urls": network.lan_urls(network.NET_PORT, "https") if network.ENABLED else []}


@app.api_route("/kobold/{path:path}", methods=["GET", "POST"])
async def kobold(path: str, request: Request):
    """Passes the page's chat requests on to KoboldCpp, which stays private to this PC."""
    import urllib.error
    import urllib.request
    if path not in KOBOLD_PATHS:
        raise HTTPException(404, "Not available.")
    if path.startswith("api/admin/") and network.is_remote(request.client.host if request.client else ""):
        raise HTTPException(403, "Switching models only works on the PC itself.")
    body = await request.body() if request.method == "POST" else None
    url = f"{KOBOLD}/{path}" + (f"?{request.url.query}" if request.url.query else "")
    req = urllib.request.Request(url, data=body, method=request.method,
                                 headers={"Content-Type": request.headers.get("content-type", "application/json")})
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # never a system proxy
    try:
        resp = await run_in_thread(lambda: direct.open(req, timeout=900))
    except urllib.error.HTTPError as e:
        return Response(e.read(), status_code=e.code, media_type=e.headers.get("content-type"))
    except OSError:
        return JSONResponse({"detail": "The model (KoboldCpp) isn't running."}, status_code=502)

    def stream():                      # streams replies as they're written
        try:
            while chunk := resp.read1(8192):
                yield chunk
        finally:
            resp.close()
    return StreamingResponse(stream(), status_code=resp.status, media_type=resp.headers.get("content-type"))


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
    # Same-origin only: the page's own address (127.0.0.1, or this PC's network address
    # when used from a phone). Another website open in the browser has another origin.
    if request.headers.get("origin") != f"{request.url.scheme}://{request.headers.get('host', '')}":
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
    return {"workspace": actions.WORKSPACE, "token": actions.TOKEN, "running": actions.running(),
            "trustFiles": actions.TRUST_FILES}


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


@app.post("/api/actions/append")
async def act_append(request: Request):
    return await _act(request, actions.append_file, "path", "content")


@app.post("/api/actions/delete")
async def act_delete(request: Request):
    return await _act(request, actions.delete_path, "path")


@app.post("/api/actions/run")
async def act_run(request: Request):
    return await _act(request, lambda cmd, cwd: actions.run(cmd, cwd or "."), "cmd", "cwd")


@app.post("/api/actions/commit")
async def act_commit(request: Request):
    return await _act(request, actions.commit, "path", "message")


@app.post("/api/actions/undo")
async def act_undo(request: Request):
    return await _act(request, actions.undo_commit, "project", "commit")


@app.get("/api/actions/voice/projects")
def voice_projects(request: Request):
    _token(request)
    try:
        return {"projects": voicetools.projects()}
    except (OSError, ValueError):
        return {"projects": []}


@app.post("/api/actions/voice/add")
async def voice_add(request: Request):
    _act_guard(request)
    b = await request.json()
    try:
        return await run_in_thread(voicetools.add_lines, str(b.get("project", "")), str(b.get("chapter", "")),
                                   str(b.get("event", "")), list(b.get("lines", []))[:80], str(b.get("description", "")))
    except voicetools.VoiceError as e:
        raise HTTPException(422, str(e))


@app.post("/api/actions/voice/generate")
async def voice_generate(request: Request):
    """Runs voice-tools' `voice generate` for the project (new and changed lines only)."""
    _act_guard(request)
    b = await request.json()
    try:
        cmd, folder = voicetools.generate_command(str(b.get("project", "")))
    except voicetools.VoiceError as e:
        raise HTTPException(422, str(e))
    return actions.run_fixed(cmd, folder)


@app.post("/api/actions/screenshot")
async def act_screenshot(request: Request):
    """A picture of one of his running apps (bridge/screenshot.py): localhost only."""
    _act_guard(request)
    b = await request.json()
    try:
        return await run_in_thread(screenshot.take, str(b.get("url", "")))
    except screenshot.ShotError as e:
        raise HTTPException(422, str(e))


@app.post("/api/actions/sandbox")
async def act_sandbox(request: Request):
    """Runs a JS/TS snippet in the locked box (bridge/sandbox.py): no approval needed."""
    _act_guard(request)
    body = await request.json()
    return await run_in_thread(sandbox.run, str(body.get("code", ""))[:200_000], str(body.get("lang", "ts")))


@app.post("/api/actions/study/start")
async def study_start(request: Request):
    """Study mode (bridge/study.py): he studies for `minutes`, then stops by himself."""
    _act_guard(request)
    body = await request.json()
    return study.STUDY.start(float(body.get("minutes", 60)), [str(f) for f in body.get("focus", [])][:8])


@app.get("/api/actions/study/status")
def study_status(request: Request):
    _token(request)
    return study.STUDY.status()


@app.post("/api/actions/study/stop")
def study_stop(request: Request):
    _act_guard(request)
    return study.STUDY.stop()


# ---------- Chats on the PC, memory, chat mistakes (bridge/store.py) ----------
# Open to allowed network devices too: that's how the phone sees the same chats.
async def _store(request: Request, fn, *args):
    try:
        return await run_in_thread(fn, *args)
    except store.StoreError as e:
        raise HTTPException(422, str(e))


@app.get("/api/chats")
async def chats_list(request: Request):
    return await _store(request, store.list_chats)


@app.get("/api/chats/{chat_id}")
async def chats_get(chat_id: str, request: Request):
    return await _store(request, store.get_chat, chat_id)


@app.put("/api/chats/{chat_id}")
async def chats_put(chat_id: str, request: Request):
    _guard(request)
    return await _store(request, store.put_chat, chat_id, await request.json())


@app.delete("/api/chats/{chat_id}")
async def chats_delete(chat_id: str, request: Request):
    _guard(request)
    return await _store(request, store.delete_chat, chat_id)


@app.get("/api/memory")
def memory_get():
    return {"text": store.memory_text(), "facts": store.memory_facts(), "file": store.MEMORY}


@app.post("/api/memory")
async def memory_post(request: Request):
    """{"text": …} replaces the file (the Settings editor); {"remember": …} / {"forget": …} one fact."""
    _guard(request)
    body = await request.json()
    if "remember" in body:
        return await _store(request, store.remember, body["remember"])
    if "forget" in body:
        return await _store(request, store.forget, body["forget"])
    return await _store(request, store.set_memory, str(body.get("text", ""))[:20000])


@app.get("/api/characters")
async def characters_list(request: Request):
    return await _store(request, characters.list_characters)


@app.post("/api/characters")
async def characters_save(request: Request):
    """{"id": …, "text": …} saves one; leave out id for a new one (made from its "# Name")."""
    _guard(request)
    body = await request.json()
    return await _store(request, characters.save_character, body.get("id") or None, str(body.get("text", "")))


@app.delete("/api/characters/{char_id}")
async def characters_delete(char_id: str, request: Request):
    _guard(request)
    return await _store(request, characters.delete_character, char_id)


@app.post("/api/notebook/mistake")
async def chat_mistake(request: Request):
    """A mistake he made and fixed in a normal chat (self-check): goes to notebook/mistakes.md."""
    _guard(request)
    body = await request.json()
    notebook.ensure()
    notebook.add_mistake({"area": "Chat", "topic": str(body.get("topic", "code"))[:80]}, str(body.get("text", ""))[:240])
    return {"ok": True}


@app.get("/api/notebook/mistakes")
def chat_mistakes():
    return {"items": notebook.recent_mistakes(6)}


@app.get("/notebook/{kind}/{name}")
def notebook_file(kind: str, name: str):
    """A lesson or report from his notebook, to read in the browser."""
    folder = {"lessons": notebook.LESSONS, "reports": notebook.REPORTS}.get(kind)
    path = os.path.join(folder or "", os.path.basename(name))
    if not folder or not name.endswith(".md") or not os.path.isfile(path):
        raise HTTPException(404, "No such notebook page.")
    return PlainTextResponse(open(path, encoding="utf-8").read(), media_type="text/plain; charset=utf-8")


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
    import asyncio
    import atexit
    import tls
    notebook.rebuild_index()                # picks up lessons added or edited by hand
    import schedule
    schedule.start()                        # the weekly timetable in schedule.json
    atexit.register(actions.stop_all)       # dev servers Cygwah started stop with the ears
    print(f"Actions workspace: {actions.WORKSPACE}")
    # This PC: plain http on 127.0.0.1. The home network (only when config.json turns it on):
    # https on the next port, so phones may use the microphone; or plain http without OpenSSL.
    servers = [uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning")]
    net_host = os.environ.get("CYGWAH_HOST") or "0.0.0.0"                # override: tests stay on this PC
    if network.ENABLED:
        pair = tls.ensure([u.split("//")[1].split(":")[0] for u in network.lan_urls(PORT)])
        if pair:
            servers.append(uvicorn.Config(app, host=net_host, port=network.NET_PORT, log_level="warning",
                                          ssl_certfile=pair[0], ssl_keyfile=pair[1]))
            print(f"On the home network (allowed devices + password): "
                  f"{'  '.join(network.lan_urls(network.NET_PORT, 'https'))}  (accept the certificate warning once)")
        else:
            servers[0] = uvicorn.Config(app, host=net_host, port=PORT, log_level="warning")
            print(f"On the home network (no HTTPS: OpenSSL not found, so no microphone there): "
                  f"{'  '.join(network.lan_urls(PORT))}")
        print(f"  Allowed MACs: {', '.join(sorted(network.ALLOWED))}")

    async def serve_all():
        await asyncio.gather(*(uvicorn.Server(c).serve() for c in servers))
    asyncio.run(serve_all())
