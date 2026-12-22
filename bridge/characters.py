"""Story characters you write once and reuse: characters/<id>.md, one per character.

Plain Markdown: a "# Full Name" heading, then short lines (looks, personality, hobbies,
speech, history, relationships). Edit them in Notepad or in ⚙ Settings → Characters.
"/story mira tom: ..." in the chat loads the ones you name (ui/characters.js).
A deleted character moves to characters/deleted/. README.md in the folder is the guide,
not a character.
"""
import os
import re
import threading

from store import LCLAI, StoreError

FOLDER = os.environ.get("CYGWAH_CHARACTERS") or os.path.join(LCLAI, "characters")   # override: tests only
DELETED = os.path.join(FOLDER, "deleted")
MAX_TEXT = 4000
_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
_lock = threading.Lock()


def _path(char_id: str) -> str:
    if not _ID.match(char_id or "") or char_id == "readme":
        raise StoreError("Bad character id.")
    return os.path.join(FOLDER, char_id + ".md")


def _name(text: str, fallback: str) -> str:
    m = re.search(r"^#\s+(.+)$", text, re.M)
    return m.group(1).strip()[:60] if m else fallback


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40].strip("-")
    return s or "character"


def list_characters() -> dict:
    os.makedirs(FOLDER, exist_ok=True)
    out = []
    for n in sorted(os.listdir(FOLDER)):
        if not n.endswith(".md") or n.lower() == "readme.md" or not _ID.match(n[:-3]):
            continue
        try:
            with open(os.path.join(FOLDER, n), encoding="utf-8") as f:
                text = f.read()[:MAX_TEXT]
        except OSError:
            continue
        out.append({"id": n[:-3], "name": _name(text, n[:-3]), "text": text})
    return {"characters": out, "folder": FOLDER}


def save_character(char_id: str | None, text: str) -> dict:
    text = str(text).replace("\r\n", "\n").strip()[:MAX_TEXT]
    if len(text) < 3:
        raise StoreError("The character sheet is empty.")
    with _lock:
        os.makedirs(FOLDER, exist_ok=True)
        if not char_id:                                  # new: id from the "# Name" heading
            base = _slug(_name(text, "character"))
            char_id, i = base, 2
            while os.path.exists(_path(char_id)):
                char_id, i = f"{base[:37]}-{i}", i + 1
        p = _path(char_id)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        os.replace(tmp, p)
    return {"id": char_id, "name": _name(text, char_id)}


def delete_character(char_id: str) -> dict:
    p = _path(char_id)
    with _lock:
        if os.path.exists(p):
            os.makedirs(DELETED, exist_ok=True)
            os.replace(p, os.path.join(DELETED, os.path.basename(p)))   # replaces an older deleted copy
    return {"deleted": char_id}
