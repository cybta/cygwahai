"""Night school: start Cygwah, study for a while, then shut down again. For Task Scheduler.

    night-school.bat [hours] [subjects]       e.g.  night-school.bat 3 web
                                                    night-school.bat 2 godot
                                                    night-school.bat 1.5 typescript,css
subjects: web (default), godot, everything, or areas (javascript, typescript, html, css,
tailwind, gdscript). Uses the coding model. Whatever was already running is left
running: only what night school itself started is closed at the end. The report goes
to notebook/reports/ as usual, and a log to logs/night-school.log.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

LCLAI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VT_PY = r"C:\cybta\voice-tools\.venv\Scripts\python.exe"
EARS = f"http://127.0.0.1:{os.environ.get('CYGWAH_PORT', '5002')}"     # override: tests only
KOBOLD = "http://127.0.0.1:5001"
LOG = os.path.join(LCLAI, "logs", "night-school.log")
AREAS = {"javascript": ["JavaScript"], "js": ["JavaScript"], "typescript": ["TypeScript"], "ts": ["TypeScript"],
         "html": ["HTML"], "css": ["CSS"], "tailwind": ["Tailwind"], "gdscript": ["GDScript"],
         "godot": ["Godot", "GDScript"], "web": ["HTML", "CSS", "Tailwind", "JavaScript", "TypeScript"],
         "everything": []}
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
HIDDEN = subprocess.CREATE_NO_WINDOW


def log(msg: str):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def get(url: str, headers=None, timeout=5):
    with direct.open(urllib.request.Request(url, headers=headers or {}), timeout=timeout) as r:
        return json.load(r)


def post(url: str, body: dict, headers=None, timeout=30):
    h = {"Content-Type": "application/json", "Origin": EARS, **(headers or {})}
    with direct.open(urllib.request.Request(url, json.dumps(body).encode(), h), timeout=timeout) as r:
        return json.load(r)


def up(url: str) -> bool:
    try:
        get(url, timeout=3)
        return True
    except Exception:
        return False


def wait_for(check, seconds: int, what: str):
    t0 = time.time()
    while time.time() - t0 < seconds:
        if check():
            return
        time.sleep(3)
    raise RuntimeError(f"{what} didn't start within {seconds} s")


def main():
    hours = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0
    focus = sum((AREAS.get(s.strip().lower(), []) for s in (sys.argv[2] if len(sys.argv) > 2 else "web").split(",")), [])
    log(f"Night school: {hours} h of {', '.join(focus) or 'everything'}")
    started = []
    try:
        if not up(EARS + "/api/network"):
            started.append(subprocess.Popen([VT_PY, os.path.join(LCLAI, "bridge", "server.py")], cwd=LCLAI, creationflags=HIDDEN))
            wait_for(lambda: up(EARS + "/api/network"), 120, "The ears server")
            log("started the ears server")
        model = None
        try:
            model = get(KOBOLD + "/api/v1/model")["result"]
        except Exception:
            started.append(subprocess.Popen([os.path.join(LCLAI, "koboldcpp.exe"), "--config", r"profiles\coder.kcpps"],
                                            cwd=LCLAI, creationflags=HIDDEN))
            log("starting the coding model…")
        if model and "Coder" not in model:
            post(KOBOLD + "/api/admin/reload_config", {"filename": "coder.kcpps"})
            log(f"switching {model} to the coding model…")
            time.sleep(5)
        wait_for(lambda: "Coder" in (get(KOBOLD + "/api/v1/model").get("result", "") if up(KOBOLD + "/api/v1/model") else ""),
                 600, "The coding model")
        token = get(EARS + "/api/actions/info")["token"]
        h = {"X-Cygwah-Token": token}
        s = post(EARS + "/api/actions/study/start", {"minutes": hours * 60, "focus": focus}, h)
        log(f"studying until {time.strftime('%H:%M', time.localtime(s['ends']))}")
        while True:
            time.sleep(30)
            s = get(EARS + "/api/actions/study/status", h, timeout=15)
            if not s.get("running"):
                break
        ls = s.get("lessons", [])
        v = sum("✅" in l["result"] for l in ls)
        log(f"done: {len(ls)} lessons, {v} verified" + (f" (stopped early: {s['error']})" if s.get("error") else ""))
    except Exception as e:
        log(f"night school failed: {type(e).__name__}: {e}")
    finally:
        for p in reversed(started):              # only what night school itself started
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        if started:
            log("closed what night school started")


if __name__ == "__main__":
    main()
