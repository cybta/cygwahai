"""Puts a scheduled study session on its own branch and opens a pull request.

Off unless schedule.json has "publish": true. Only that session's lessons and report
are sent, into study-notes/ (never mistakes.md, which can quote your chats, and no
Tailwind lessons: their docs have no licence). The commit is built on origin's main
with a throwaway index, so your files, staged changes and current branch aren't
touched. Needs git push access and the GitHub CLI (gh), signed in.
"""
import os
import re
import shutil
import subprocess
import tempfile
import time

import notebook

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "main"


def _run(args: list, env: dict | None = None) -> str:
    p = subprocess.run(args, cwd=REPO, env=env, capture_output=True, text=True, timeout=180,
                       stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if p.returncode:
        raise RuntimeError(f"{' '.join(args[:3])}: {(p.stderr or p.stdout).strip()[-300:]}")
    return p.stdout.strip()


def _clock(hhmm: str) -> str:
    h, m = (int(x) for x in hhmm.split(":"))
    return f"{h % 12 or 12}{f'{m:02d}' if m else ''}{'pm' if h >= 12 else 'am'}"


def branch_name(subjects: list, start: str, end: str, day: time.struct_time) -> str:
    """study/web-sql-122826-1pm-4pm"""
    words = [str(s).lower().replace("c++", "cpp").replace("c#", "csharp") for s in subjects]
    slug = "-".join(re.sub(r"[^a-z0-9]+", "", w) for w in words)
    return f"study/{slug}-{time.strftime('%m%d%y', day)}-{_clock(start)}-{_clock(end)}"


def files_for(state: dict) -> dict:
    """{path in the repo: file on disk} for what may be published."""
    folder = f"study-notes/{time.strftime('%Y-%m-%d', time.localtime(state['started']))}"
    out = {f"{folder}/{os.path.basename(x['file'])}": x["file"] for x in state.get("lessons", [])
           if not x["topic"].startswith("Tailwind:") and os.path.isfile(x["file"])}
    if out and state.get("report"):
        path = os.path.join(notebook.REPORTS, f"session-{state['id']}.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(l for l in state["report"].splitlines()
                              if "Tailwind:" not in l and not l.startswith("- Ended early")) + "\n")
        out[f"{folder}/report-{state['id']}.md"] = path
    return out


def tree_for(files: dict) -> str:
    """A git tree: origin's main plus the files, made in a throwaway index."""
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(tmp, "index"))
        _run(["git", "read-tree", f"origin/{BASE}"], env)
        for dest, src in files.items():
            blob = _run(["git", "hash-object", "-w", "--", src])
            _run(["git", "update-index", "--add", "--cacheinfo", f"100644,{blob},{dest}"], env)
        return _run(["git", "write-tree"], env)


def publish(state: dict, subjects: list, start: str, end: str) -> str | None:
    """The pull request's address, or None if there was nothing to send."""
    files = files_for(state)
    if not files:
        return None
    _run(["git", "fetch", "--quiet", "origin", BASE])
    name = branch_name(subjects, start, end, time.localtime(state["started"]))
    if _run(["git", "ls-remote", "--heads", "origin", name]):     # a second session in the same slot
        name += f"-{time.strftime('%H%M%S')}"
    title = f"Study notes: {', '.join(subjects)} ({time.strftime('%Y-%m-%d', time.localtime(state['started']))})"
    env = dict(os.environ, GIT_AUTHOR_NAME="Cygwah", GIT_AUTHOR_EMAIL="cygwah@localhost",
               GIT_COMMITTER_NAME="Cygwah", GIT_COMMITTER_EMAIL="cygwah@localhost")
    commit = _run(["git", "commit-tree", tree_for(files), "-p", f"origin/{BASE}", "-m", title], env)
    _run(["git", "push", "--quiet", "origin", f"{commit}:refs/heads/{name}"])
    gh = shutil.which("gh")
    if not gh:
        return f"pushed branch {name} (no pull request: the GitHub CLI isn't installed)"
    body = "Written by Cygwah during a scheduled study session. Check before merging: a passing check " \
           "doesn't prove the explanation is right.\n\n" + \
           "\n".join(f"- {x['result']}: {x['topic']}" for x in state["lessons"] if not x["topic"].startswith("Tailwind:"))
    return _run([gh, "pr", "create", "--base", BASE, "--head", name, "--title", title, "--body", body[:60000]])
