"""Cygwah's hands: file and command actions, locked to one workspace folder.

The page asks you before every write, delete or command; reading and listing run
on their own. This module enforces the folder lock itself, so even a request the
page didn't mean to send can't touch a file outside the workspace:
  - every path is resolved (.., links, junctions) and must stay inside WORKSPACE
  - every file that is changed or deleted is first copied to .cygwah-backup/<time>/
Commands start inside the workspace, but once running a command can do anything
your user account can (an npm install script, for one): that's why each needs approval.
"""
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time

WINDOWS = sys.platform == "win32"


def _settings() -> dict:
    """The "actions" part of config.json: {"workspace": "...", "allowFileChanges": true}."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.json")
    try:
        with open(path, encoding="utf-8") as f:
            return dict(json.load(f).get("actions", {}))
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


SETTINGS = _settings()
WORKSPACE = os.path.realpath(os.path.expanduser(
    os.environ.get("CYGWAH_WORKSPACE") or SETTINGS.get("workspace")
    or (r"C:\cybta\cygwahai-tests" if WINDOWS else "~/cygwahai-tests")))
# Write, append and delete without asking. Commands still ask: they aren't held inside the folder.
TRUST_FILES = SETTINGS.get("allowFileChanges") is True
BACKUP_DIR = ".cygwah-backup"
SKIP_DIRS = {"node_modules", ".git", BACKUP_DIR, "dist", ".vite", "__pycache__"}
MAX_READ = 200_000
MAX_LINES = 3000                       # output kept per command
TOKEN = secrets.token_urlsafe(24)      # new on every start; the page must send it
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07")
URL = re.compile(r"https?://(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?[^\s\x1b'\"<>]*")


class ActionError(ValueError):
    """Shown to the user and to Cygwah as-is."""


def inside(rel: str) -> str:
    """The absolute path for `rel`, or ActionError if it would leave the workspace."""
    rel = (rel or ".").strip().strip('"').replace("/", os.sep)
    path = os.path.realpath(os.path.join(WORKSPACE, rel))
    if os.path.commonpath([path, WORKSPACE]) != WORKSPACE:
        raise ActionError(f"'{rel}' is outside the workspace ({WORKSPACE}). Only files in there can be used.")
    return path


def changeable(rel_path: str) -> str:
    """inside(), for changes: never git's own folder (a hook written there would run as a program
    at the next commit) or the backups."""
    p = inside(rel_path)
    parts = [x.lower() for x in os.path.relpath(p, WORKSPACE).split(os.sep)]
    if ".git" in parts or BACKUP_DIR in parts:
        raise ActionError(f"'{rel_path}': .git and {BACKUP_DIR} can't be changed.")
    return p


def rel(path: str) -> str:
    return os.path.relpath(path, WORKSPACE).replace(os.sep, "/")


def ensure_workspace():
    os.makedirs(WORKSPACE, exist_ok=True)


# ---------- Files ----------
def list_dir(path: str = ".", depth: int = 3) -> str:
    root = inside(path)
    if not os.path.isdir(root):
        raise ActionError(f"No folder '{path}'.")
    lines, count = [], 0
    for dirpath, dirs, files in os.walk(root):
        level = os.path.relpath(dirpath, root).count(os.sep) + (0 if dirpath == root else 1)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        if level >= depth:
            dirs[:] = []
        indent = "  " * level
        if dirpath != root:
            lines.append(f"{indent[:-2]}{os.path.basename(dirpath)}/")
        for f in sorted(files):
            lines.append(f"{indent}{f}")
            count += 1
            if count > 400:
                return "\n".join(lines + ["… (more files not shown)"])
    skipped = [d for d in SKIP_DIRS if os.path.isdir(os.path.join(root, d))]
    note = f"\n(not listed: {', '.join(sorted(skipped))})" if skipped else ""
    return ("\n".join(lines) or "(empty folder)") + note


def read_file(path: str) -> str:
    p = inside(path)
    if not os.path.isfile(p):
        raise ActionError(f"No file '{path}'.")
    with open(p, "rb") as f:
        data = f.read(MAX_READ + 1)
    if b"\x00" in data[:4096]:
        raise ActionError(f"'{path}' is a binary file.")
    text = data[:MAX_READ].decode("utf-8", errors="replace")
    return text + ("\n… (file cut at 200 KB)" if len(data) > MAX_READ else "")


def _backup(p: str) -> str | None:
    if not os.path.exists(p):
        return None
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
    dest = os.path.join(WORKSPACE, BACKUP_DIR, stamp, os.path.relpath(p, WORKSPACE))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    (shutil.copytree if os.path.isdir(p) else shutil.copy2)(p, dest)
    return rel(dest)


def write_file(path: str, content: str) -> dict:
    p = changeable(path)
    if os.path.isdir(p):
        raise ActionError(f"'{path}' is a folder.")
    backup = _backup(p)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    return {"path": rel(p), "backup": backup, "bytes": len(content.encode("utf-8"))}


def append_file(path: str, content: str) -> dict:
    """Adds to the end of a file: lets Cygwah write a file too long for one reply in parts."""
    p = changeable(path)
    if not os.path.isfile(p):
        raise ActionError(f"No file '{path}' to add to: create it with write first.")
    backup = _backup(p)
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(content)
    return {"path": rel(p), "backup": backup, "bytes": os.path.getsize(p)}


def delete_path(path: str) -> dict:
    p = changeable(path)
    if p == WORKSPACE:
        raise ActionError("The workspace folder itself can't be deleted.")
    if not os.path.exists(p):
        raise ActionError(f"Nothing at '{path}'.")
    backup = _backup(p)
    (shutil.rmtree if os.path.isdir(p) else os.remove)(p)
    return {"path": rel(p), "backup": backup}


# ---------- Git: a local commit after each round of his changes ----------
GITIGNORE = "node_modules/\ndist/\n.vite/\n.godot/\n*.log\n"


def _git(folder: str, *args: str) -> subprocess.CompletedProcess:
    # His own name on commits, never yours; local only (nothing here pushes).
    return subprocess.run(["git", "-c", "user.name=Cygwah", "-c", "user.email=cygwah@localhost",
                           "-c", "core.autocrlf=false",
                           "-c", f"core.hooksPath={os.devnull}", *args], cwd=folder, capture_output=True, text=True,
                          timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def commit(path: str, message: str) -> dict:
    """Commits everything in the project folder `path` (top folder in the workspace)."""
    top = os.path.normpath(path or ".").replace("\\", "/").split("/")[0]
    if top in (".", "", BACKUP_DIR):
        raise ActionError("Commits are made per project folder, not for the whole workspace.")
    folder = inside(top)
    if not os.path.isdir(folder):
        raise ActionError(f"No project folder '{top}'.")
    if not os.path.isdir(os.path.join(folder, ".git")):
        if not os.path.exists(os.path.join(folder, ".gitignore")):
            with open(os.path.join(folder, ".gitignore"), "w", encoding="utf-8") as f:
                f.write(GITIGNORE)
        r = _git(folder, "init", "-q")
        if r.returncode:
            raise ActionError("git init failed: " + r.stderr.strip()[:200])
    _git(folder, "add", "-A")
    if not _git(folder, "status", "--porcelain").stdout.strip():
        return {"project": top, "commit": None, "note": "nothing changed"}
    r = _git(folder, "commit", "-q", "-m", (message.strip() or "changes")[:200])   # author: Cygwah
    if r.returncode:
        raise ActionError("git commit failed: " + (r.stderr or r.stdout).strip()[:200])
    sha = _git(folder, "rev-parse", "--short", "HEAD").stdout.strip()
    files = _git(folder, "show", "--stat", "--format=", "HEAD").stdout.strip().splitlines()
    return {"project": top, "commit": sha, "summary": files[-1].strip() if files else ""}


def undo_commit(project: str, sha: str) -> dict:
    """Undoes one of his commits with a new 'revert' commit (history stays, nothing is lost)."""
    folder = inside(os.path.normpath(project).split(os.sep)[0])
    if not re.fullmatch(r"[0-9a-f]{4,40}", sha or ""):
        raise ActionError("Bad commit id.")
    r = _git(folder, "revert", "--no-edit", sha)
    if r.returncode:
        _git(folder, "revert", "--abort")
        raise ActionError("Couldn't undo automatically (later changes touch the same lines): " +
                          (r.stderr or r.stdout).strip()[:200])
    return {"project": project, "reverted": sha, "commit": _git(folder, "rev-parse", "--short", "HEAD").stdout.strip()}


# ---------- Commands ----------
class Job:
    def __init__(self, cmd: str, cwd: str):
        self.id = secrets.token_hex(4)
        self.cmd, self.cwd = cmd, cwd
        self.lines: list[str] = []
        self.dropped = 0
        self.code: int | None = None
        self.started = time.time()
        self.urls: list[str] = []
        env = dict(os.environ, CI="1", FORCE_COLOR="0", NO_COLOR="1", npm_config_yes="true")
        # A new process group and no console input: prompts can't hang it, Stop kills it all.
        shell = (["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", cmd]
                 if WINDOWS else ["/bin/zsh", "-f", "-c", cmd])
        group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
                 if WINDOWS else {"start_new_session": True})
        self.proc = subprocess.Popen(shell, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **group)
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self):
        for raw in iter(self.proc.stdout.readline, b""):
            line = ANSI.sub("", raw.decode("utf-8", errors="replace")).rstrip("\r\n")
            self.lines.append(line)
            for u in URL.findall(line):
                u = u.rstrip(".,/)") + "/"
                if u not in self.urls:
                    self.urls.append(u)
            if len(self.lines) > MAX_LINES:
                del self.lines[:500]
                self.dropped += 500
        self.code = self.proc.wait()

    def stop(self):
        if self.code is None:
            if WINDOWS:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)], capture_output=True)
            else:
                try:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

    def view(self, since: int = 0) -> dict:
        start = max(0, since - self.dropped)
        return {"id": self.id, "cmd": self.cmd, "cwd": rel(self.cwd), "done": self.code is not None,
                "code": self.code, "next": self.dropped + len(self.lines), "lines": self.lines[start:],
                "urls": self.urls, "seconds": round(time.time() - self.started, 1)}


JOBS: dict[str, Job] = {}


def to_powershell(cmd: str) -> str:
    """Fixes the bash/cmd habits models have, for Windows PowerShell 5.1:
    `a && b` -> run b only if a worked, and `mkdir -p` -> `mkdir -Force`.
    Text inside quotes is left alone (node -e "a && b" keeps its &&)."""
    out, quote, i = [], None, 0
    while i < len(cmd):
        c = cmd[i]
        if quote:
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif cmd.startswith("&&", i):
            while out and out[-1] == " ":
                out.pop()
            out.append("; if (-not $?) { exit 1 }; ")
            i += 2
            while i < len(cmd) and cmd[i] == " ":
                i += 1
            continue
        out.append(c)
        i += 1
    return re.sub(r"(?im)^(\s*|.*;\s*)mkdir\s+-p\b", r"\1mkdir -Force", "".join(out))


def run_fixed(cmd: str, folder: str) -> dict:
    """A command the bridge itself chose (voice-tools' generate), in a folder outside the workspace."""
    job = Job(cmd, folder)
    JOBS[job.id] = job
    return job.view()


def run(cmd: str, cwd: str = ".") -> dict:
    cmd = (cmd or "").strip()
    if not cmd:
        raise ActionError("Empty command.")
    ensure_workspace()
    folder = inside(cwd)
    if os.path.isfile(folder):
        raise ActionError(f"'{cwd}' is a file, not a folder.")
    os.makedirs(folder, exist_ok=True)      # "cd: new-folder" then a command: make the folder
    ps = to_powershell(cmd) if WINDOWS else cmd
    job = Job(ps, folder)
    if ps != cmd:
        job.lines.insert(0, f"(ran as PowerShell: {ps})")
    JOBS[job.id] = job
    return job.view()


def job(job_id: str) -> Job:
    if job_id not in JOBS:
        raise ActionError("Unknown command.")
    return JOBS[job_id]


def running() -> list[dict]:
    return [{"id": j.id, "cmd": j.cmd, "urls": j.urls} for j in JOBS.values() if j.code is None]


def stop_all():
    for j in JOBS.values():
        j.stop()
