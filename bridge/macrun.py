"""Runs a Python or C++ snippet on a Mac, locked in by macOS's sandbox-exec.

The code (and the C++ compiler) can't read anything under /Users or /Volumes except
its own temporary folder, can't write outside it, and can't use the network. The
finished program also can't start other programs. Elsewhere (Windows) there is no
such lock here, so these languages aren't run at all.
"""
import os
import secrets
import shutil
import signal
import subprocess
import sys
import time

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sandbox")
AVAILABLE = sys.platform == "darwin" and os.path.exists("/usr/bin/sandbox-exec")
LANGS = {"python": "py", "py": "py", "python3": "py", "cpp": "cpp", "c++": "cpp", "cc": "cpp", "cxx": "cpp"}
MAX_OUTPUT = 12_000


def _profile(box: str, fork: bool) -> str:
    quoted = box.replace("\\", "\\\\").replace('"', '\\"')
    return ('(version 1)(allow default)(deny network*)(deny file-write*)'
            '(deny file-read* (subpath "/Users") (subpath "/Volumes"))'
            f'(allow file-read-metadata)(allow file-read* file-write* (subpath "{quoted}"))'
            '(allow file-write* (literal "/dev/null"))' + ("" if fork else "(deny process-fork)"))


def _boxed(cmd: list, box: str, timeout: float, fork: bool) -> tuple[str, int | None]:
    env = {"PATH": "/usr/bin:/bin", "HOME": box, "TMPDIR": box, "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.Popen(["/usr/bin/sandbox-exec", "-p", _profile(box, fork), *cmd], cwd=box, env=env,
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         start_new_session=True)
    try:
        out, _ = p.communicate(timeout=timeout)
        code = p.returncode
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, _ = p.communicate()
        out, code = out + f"\n(stopped: ran longer than {timeout:.0f} s)".encode(), None
    return out.decode("utf-8", "replace"), code


def run(source: str, lang: str, timeout: float = 10.0) -> dict:
    kind = LANGS[lang.lower()]
    if not AVAILABLE:
        return {"ok": False, "code": None, "output": "Python and C++ can only be run on a Mac.", "timedOut": False, "seconds": 0}
    os.makedirs(ROOT, exist_ok=True)
    box = os.path.realpath(os.path.join(ROOT, time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)))
    os.makedirs(box)
    t0 = time.time()
    try:
        with open(os.path.join(box, "main." + kind), "w", encoding="utf-8") as f:
            f.write(source)
        if kind == "py":
            # The real interpreter, not .venv's link (that lives under /Users, which is closed).
            python = os.path.realpath(getattr(sys, "_base_executable", sys.executable))
            out, code = _boxed([python, "-I", "-S", "main.py"], box, timeout, fork=False)
        else:
            out, code = _boxed(["/usr/bin/clang++", "-std=c++17", "-Wall", "main.cpp", "-o", "main"], box, 60, fork=True)
            if code == 0:
                out, code = _boxed([os.path.join(box, "main")], box, timeout, fork=False)
    finally:
        shutil.rmtree(box, ignore_errors=True)
    out = out.replace(box + os.sep, "")
    if len(out) > MAX_OUTPUT:
        out = out[:MAX_OUTPUT] + "\n… (output cut)"
    return {"ok": code == 0, "code": code, "output": out.strip(), "timedOut": "(stopped: ran longer" in out,
            "seconds": round(time.time() - t0, 2)}
