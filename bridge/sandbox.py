"""Runs a snippet of Cygwah's JavaScript or TypeScript in a locked box, without asking.

Node 22's permission model (--permission) shuts the script into a fresh temporary
folder: it can read and write only there, and can't start other programs, workers or
native add-ons. Tested: reading C:\\Windows\\win.ini, writing to the user profile and
running `whoami` all fail with ERR_ACCESS_DENIED. It CAN still use the network
(Node 22 doesn't restrict that). Each run has a time limit and its output is capped.
TypeScript runs directly (Node 22.18+ strips the types).
"""
import os
import re
import secrets
import shutil
import subprocess
import sys
import time

import macrun

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sandbox")
EXT = {"js": ".mjs", "javascript": ".mjs", "mjs": ".mjs", "cjs": ".cjs",
       "ts": ".ts", "typescript": ".ts", "mts": ".mts"}
MAX_OUTPUT = 12_000


# ---------- GDScript (Godot) ----------
# Godot has no sandbox like Node's: a script could open files or start programs. So
# before running, the code is checked for anything that reaches outside the engine,
# and it runs in a throwaway project folder that is deleted afterwards. This blocks
# the obvious ways out, but it's a filter, not a locked box.
GODOT = os.environ.get("CYGWAH_GODOT") or next(
    (p for p in [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Godot", n)
                 for n in ("Godot_v4.8-stable_win64_console.exe", "Godot_v4.8-stable_win64.exe")] if os.path.isfile(p)), "")
GD_BLOCKED = re.compile(
    r"\b(OS\s*\.\s*(execute|execute_with_pipe|create_process|create_instance|shell_open|shell_show_in_file_manager|kill|"
    r"move_to_trash|set_environment|unset_environment|open_midi_inputs|request_permission)|FileAccess|DirAccess|"
    r"ResourceSaver|ResourceLoader|ProjectSettings\s*\.\s*save|HTTPRequest|HTTPClient|TCPServer|StreamPeerTCP|"
    r"PacketPeerUDP|UDPServer|WebSocket\w*|ENet\w*|MultiplayerPeer|JavaScriptBridge|JavaClassWrapper|GDExtension\w*|"
    r"Engine\s*\.\s*get_singleton|ClassDB|Expression|str_to_var|bytes_to_var\w*|load|preload|call|callv|call_deferred|"
    r"Callable|set_script|get_script|Thread|Semaphore|Mutex|OS\.get_environment|EditorInterface|EditorPlugin)\b|"
    r"user://|res://\.\.|\.\./")
GD_PROJECT = 'config_version=5\n[application]\nconfig/name="cygwah-sandbox"\n[debug]\ngdscript/warnings/enable=false\n'


def gd_check(code: str) -> str | None:
    """None if the script may run; otherwise why not."""
    found = GD_BLOCKED.search(code)
    if found:
        return f"Not run: `{found.group(0)}` reaches outside the engine (files, programs, network or loading code), and GDScript has no sandbox."
    if not re.search(r"^\s*extends\s+(SceneTree|MainLoop)\b", code, re.M):
        return "Not run: to run on its own, a GDScript file must start with `extends SceneTree` and do its work in `_init()`, ending with `quit()`."
    return None


def run_gdscript(code: str, timeout: float = 25.0) -> dict:
    if not GODOT:
        return {"ok": False, "code": None, "output": "Godot 4.8 wasn't found, so GDScript can't be run.", "timedOut": False, "seconds": 0}
    why = gd_check(code)
    if why:
        return {"ok": False, "code": None, "output": why, "timedOut": False, "seconds": 0, "blocked": True}
    box = os.path.join(ROOT, time.strftime("%Y%m%d-%H%M%S-gd-") + secrets.token_hex(3))
    os.makedirs(box)
    with open(os.path.join(box, "project.godot"), "w", encoding="utf-8") as f:
        f.write(GD_PROJECT)
    with open(os.path.join(box, "main.gd"), "w", encoding="utf-8", newline="\n") as f:
        f.write(code)
    t0, timed_out, lines = time.time(), False, []
    p = subprocess.Popen([GODOT, "--headless", "--no-header", "--path", box, "--script", "res://main.gd"],
                         cwd=box, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    import threading
    reader = threading.Thread(target=lambda: lines.extend(iter(p.stdout.readline, b"")), daemon=True)
    reader.start()
    error_at = None
    try:
        while p.poll() is None:
            # After a script error Godot just sits there: stop it a moment later.
            if error_at is None and any(re.search(rb"SCRIPT ERROR|Parse Error", l) for l in lines):
                error_at = time.time()
            if error_at and time.time() - error_at > 0.7:
                break
            if time.time() - t0 > timeout:
                timed_out = True
                break
            time.sleep(0.1)
    finally:
        if p.poll() is None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        reader.join(2)
        code_ = p.poll() if not error_at and not timed_out else None
        shutil.rmtree(box, ignore_errors=True)
    out = b"".join(lines).decode("utf-8", "replace")
    if timed_out:
        out += f"\n(stopped: ran longer than {timeout:.0f} s; did it call quit()?)"
    out = re.sub(r"(?i)" + re.escape(box.replace(os.sep, "/")) + "/?|" + re.escape(box) + r"\\?", "", out)
    # Godot exits 0 even after a script error, so errors in the output count as a failure.
    # quit() doesn't stop a script on the spot, so a failed check can still be followed by
    # PASS: any line starting with FAIL counts as a failure too.
    failed = bool(re.search(r"SCRIPT ERROR|Parse Error|ERROR:|^\s*FAIL\b", out, re.M))
    if len(out) > MAX_OUTPUT:
        out = out[:MAX_OUTPUT] + "\n… (output cut)"
    return {"ok": code_ == 0 and not timed_out and not failed, "code": code_, "output": out.strip(),
            "timedOut": timed_out, "seconds": round(time.time() - t0, 2)}


# ---------- SQL (SQLite) ----------
def run_sql(code: str, timeout: float = 10.0) -> dict:
    """An empty in-memory database in a separate Python (bridge/sqlrun.py): no files."""
    runner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sqlrun.py")
    t0 = time.time()
    timed_out = False
    try:
        p = subprocess.run([sys.executable, "-I", runner], input=code.encode("utf-8"), capture_output=True,
                           timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out, code_ = (p.stdout + p.stderr).decode("utf-8", "replace"), p.returncode
    except subprocess.TimeoutExpired:
        out, code_, timed_out = f"(stopped: ran longer than {timeout:.0f} s)", None, True
    if len(out) > MAX_OUTPUT:
        out = out[:MAX_OUTPUT] + "\n… (output cut)"
    return {"ok": code_ == 0, "code": code_, "output": out.strip(), "timedOut": timed_out,
            "seconds": round(time.time() - t0, 2)}


def run(code: str, lang: str = "ts", timeout: float = 10.0) -> dict:
    if (lang or "").lower() in ("sql", "sqlite"):
        return run_sql(code, timeout)
    if (lang or "").lower() in macrun.LANGS:
        return macrun.run(code, lang, timeout)
    if (lang or "").lower() in ("gdscript", "gd"):
        return run_gdscript(code)
    ext = EXT.get((lang or "ts").lower())
    if not ext:
        return {"ok": False, "code": None, "output": f"Can't run '{lang}' code here (only JavaScript and TypeScript).",
                "timedOut": False, "seconds": 0}
    box = os.path.join(ROOT, time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3))
    os.makedirs(box)
    main = os.path.join(box, "main" + ext)
    with open(main, "w", encoding="utf-8", newline="\n") as f:
        f.write(code)
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("NODE_OPTIONS", "NODE_PATH")}
    env.update(NO_COLOR="1", FORCE_COLOR="0")
    cmd = ["node", "--permission", f"--allow-fs-read={box}", f"--allow-fs-write={box}",
           "--disable-warning=ExperimentalWarning", main]
    t0 = time.time()
    timed_out = False
    try:
        p = subprocess.run(cmd, cwd=box, env=env, capture_output=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out, code_ = (p.stdout + p.stderr).decode("utf-8", "replace"), p.returncode
    except subprocess.TimeoutExpired as e:
        out = ((e.stdout or b"") + (e.stderr or b"")).decode("utf-8", "replace") + f"\n(stopped: ran longer than {timeout:.0f} s)"
        code_, timed_out = None, True
    except FileNotFoundError:
        out, code_ = "Node.js is not installed, so code can't be run.", None
    finally:
        shutil.rmtree(box, ignore_errors=True)
    # Hide the box's own path (Node shows it as C:\…\main.ts and as file:///c:/…/main.ts).
    import re
    pattern = "|".join(re.escape(v) for v in (box + os.sep, box.replace(os.sep, "/") + "/", box))
    out = re.sub(r"(?:file:///)?(?i:" + pattern + ")", "", out)
    if len(out) > MAX_OUTPUT:
        out = out[:MAX_OUTPUT] + "\n… (output cut)"
    return {"ok": code_ == 0 and not timed_out, "code": code_, "output": out.strip(),
            "timedOut": timed_out, "seconds": round(time.time() - t0, 2)}
