"""Things Cygwah keeps on the PC rather than in a browser.

  chats/<id>.json   every chat, so the PC and your phone see the same ones and clearing
                    the browser loses nothing. A deleted chat moves to chats/deleted/.
  memory.md         facts about you he remembers between chats ("uses Tailwind v4").
                    Plain text: edit it, or in ⚙ Settings → Memory.
"""
import json
import os
import re
import shutil
import threading
import time

LCLAI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHATS = os.environ.get("CYGWAH_CHATS") or os.path.join(LCLAI, "chats")      # override: tests only
DELETED = os.path.join(CHATS, "deleted")
MEMORY = os.environ.get("CYGWAH_MEMORY") or os.path.join(LCLAI, "memory.md")
MAX_FACTS = 60
_lock = threading.Lock()
_ID = re.compile(r"^[\w-]{1,40}$")


class StoreError(ValueError):
    pass


def _path(chat_id: str) -> str:
    if not _ID.match(chat_id or ""):
        raise StoreError("Bad chat id.")
    return os.path.join(CHATS, chat_id + ".json")


def list_chats() -> dict:
    os.makedirs(CHATS, exist_ok=True)
    out = []
    for n in os.listdir(CHATS):
        if n.endswith(".json"):
            try:
                with open(os.path.join(CHATS, n), encoding="utf-8") as f:
                    c = json.load(f)
                out.append({"id": c["id"], "title": c.get("title", ""), "updated": c.get("updated", 0)})
            except (OSError, ValueError, KeyError):
                pass
    deleted = [n[:-5] for n in os.listdir(DELETED) if n.endswith(".json")] if os.path.isdir(DELETED) else []
    return {"chats": out, "deleted": deleted}


def get_chat(chat_id: str) -> dict:
    p = _path(chat_id)
    if not os.path.exists(p):
        raise StoreError("No such chat.")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def put_chat(chat_id: str, chat: dict) -> dict:
    p = _path(chat_id)
    if chat.get("id") != chat_id:
        raise StoreError("Chat id doesn't match.")
    with _lock:
        if os.path.exists(p):                       # keep whichever copy is newer
            try:
                with open(p, encoding="utf-8") as f:
                    if json.load(f).get("updated", 0) > chat.get("updated", 0):
                        return {"saved": False, "reason": "the PC has a newer copy"}
            except (OSError, ValueError):
                pass
        os.makedirs(CHATS, exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(chat, f, ensure_ascii=False)
        os.replace(tmp, p)
    return {"saved": True}


def delete_chat(chat_id: str) -> dict:
    p = _path(chat_id)
    with _lock:
        if os.path.exists(p):
            os.makedirs(DELETED, exist_ok=True)
            shutil.move(p, os.path.join(DELETED, os.path.basename(p)))
    return {"deleted": chat_id}


# ---------- Memory ----------
HEADER = "# What Cygwah remembers about you\n\nOne fact per line. Edit or delete freely.\n\n"


def memory_text() -> str:
    try:
        with open(MEMORY, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def memory_facts() -> list[str]:
    return [l[2:].strip() for l in memory_text().splitlines() if l.startswith("- ") and l[2:].strip()]


def set_memory(text: str) -> dict:
    with _lock, open(MEMORY, "w", encoding="utf-8") as f:
        f.write(text if text.strip() else "")
    return {"facts": len(memory_facts())}


def remember(fact: str) -> dict:
    fact = re.sub(r"\s+", " ", str(fact)).strip().lstrip("-• ").strip()[:200]
    if len(fact) < 3:
        raise StoreError("Nothing to remember.")
    facts = memory_facts()
    if any(fact.lower() == f.lower() for f in facts):
        return {"added": False, "facts": len(facts)}
    facts = (facts + [fact])[-MAX_FACTS:]
    with _lock, open(MEMORY, "w", encoding="utf-8") as f:
        f.write(HEADER + "".join(f"- {x}\n" for x in facts))
    return {"added": True, "facts": len(facts)}


def forget(fact: str) -> dict:
    facts = [f for f in memory_facts() if f.lower() != str(fact).strip().lower()]
    with _lock, open(MEMORY, "w", encoding="utf-8") as f:
        f.write(HEADER + "".join(f"- {x}\n" for x in facts))
    return {"facts": len(facts)}
