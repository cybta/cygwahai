"""Runs a snippet of Cygwah's JavaScript or TypeScript in a locked box, without asking.

Node 22's permission model (--permission) shuts the script into a fresh temporary
folder: it can read and write only there, and can't start other programs, workers or
native add-ons. Tested: reading C:\\Windows\\win.ini, writing to the user profile and
running `whoami` all fail with ERR_ACCESS_DENIED. It CAN still use the network
(Node 22 doesn't restrict that). Each run has a time limit and its output is capped.
TypeScript runs directly (Node 22.18+ strips the types).
"""
import os
import secrets
import shutil
import subprocess
import time

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sandbox")
EXT = {"js": ".mjs", "javascript": ".mjs", "mjs": ".mjs", "cjs": ".cjs",
       "ts": ".ts", "typescript": ".ts", "mts": ".mts"}
MAX_OUTPUT = 12_000


def run(code: str, lang: str = "ts", timeout: float = 10.0) -> dict:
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
                           stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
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
