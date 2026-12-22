"""Cygwah writes dialogue into your voice-tools projects (C:\\cybta\\voice-tools\\projects).

He proposes lines as a ```voicelines block (see ui/actions.js); you click Apply, the
lines are added to the chapter/event (created if new), and voice-tools can then make
the voices ("Generate voices" runs `voice generate --project …`, only new and changed
lines). Before every change the project file is copied to backups/voice-tools/.
Characters must already exist in the project's "voices", so a line never ends up
without a voice. The file keeps voice-tools' own formatting (2-space JSON).
"""
import json
import os
import re
import shutil
import time

VOICE_TOOLS = os.environ.get("VOICE_TOOLS", r"C:\cybta\voice-tools")
PROJECTS = os.path.join(VOICE_TOOLS, "projects")
LCLAI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKUPS = os.path.join(LCLAI, "backups", "voice-tools")


class VoiceError(ValueError):
    pass


def _files() -> list[str]:
    return sorted(n for n in os.listdir(PROJECTS) if n.endswith(".json")) if os.path.isdir(PROJECTS) else []


def _load(name: str) -> tuple[str, dict]:
    """A project by its name ("Carpentry Sim") or file name ("carpentry_sim")."""
    want = name.strip().lower()
    for f in _files():
        path = os.path.join(PROJECTS, f)
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if want in (str(data.get("name", "")).lower(), f[:-5].lower(), f.lower()):
            return path, data
    raise VoiceError(f"No voice-tools project called '{name}'. Projects: " +
                     ", ".join(_name(f) for f in _files()) or "none")


def _name(f: str) -> str:
    with open(os.path.join(PROJECTS, f), encoding="utf-8") as fh:
        return json.load(fh).get("name", f[:-5])


def projects() -> list[dict]:
    """A short outline of each project, for Cygwah's instructions."""
    out = []
    for f in _files():
        with open(os.path.join(PROJECTS, f), encoding="utf-8") as fh:
            d = json.load(fh)
        out.append({"name": d.get("name", f[:-5]), "characters": list(d.get("voices", {})),
                    "chapters": [{"chapter": c.get("chapter", ""), "events": [e.get("event", "") for e in c.get("events", [])]}
                                 for c in d.get("script", [])]})
    return out


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40] or "event"


def _match(items: list[dict], key: str, title: str) -> dict | None:
    t = title.strip().lower()
    return next((x for x in items if str(x.get(key, "")).strip().lower() == t), None) or \
        next((x for x in items if str(x.get(key, "")).strip().lower().startswith(t)), None)


def add_lines(project: str, chapter: str, event: str, lines: list, description: str = "") -> dict:
    path, data = _load(project)
    voices = {v.lower(): v for v in data.get("voices", {})}
    clean = []
    for item in lines:
        who, text = str(item.get("character", "")).strip(), str(item.get("line", "")).strip()
        if not text:
            continue
        if who.lower() not in voices:
            raise VoiceError(f"'{who}' has no voice in {data.get('name')}. Characters: {', '.join(voices.values())}")
        clean.append((voices[who.lower()], text))
    if not clean:
        raise VoiceError("No lines to add.")
    script = data.setdefault("script", [])
    ch = _match(script, "chapter", chapter)
    new_chapter = ch is None
    if new_chapter:
        ch = {"chapter": chapter.strip(), "events": []}
        script.append(ch)
    ev = _match(ch["events"], "event", event)
    new_event = ev is None
    if new_event:
        ev = {"event": event.strip(), "description": description.strip(), "audios": []}
        ch["events"].append(ev)
    audios = ev.setdefault("audios", [])
    base = re.sub(r"_line\d+$", "", audios[0]["name"]) if audios and audios[0].get("name") else _slug(ev["event"])
    used = [int(m.group(1)) for a in audios if (m := re.search(r"_line(\d+)$", str(a.get("name", ""))))]
    n = max(used, default=0)
    added = []
    for who, text in clean:
        n += 1
        a = {"name": f"{base}_line{n}", "character": who, "line": text}
        audios.append(a)
        added.append(a)
    os.makedirs(BACKUPS, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S") + f"_{int(time.time() * 1000) % 1000:03d}"   # 2 changes a second apart
    backup = os.path.join(BACKUPS, f"{os.path.basename(path)[:-5]}_{stamp}.json")
    shutil.copy2(path, backup)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)       # voice-tools' own format
    os.replace(tmp, path)
    return {"project": data.get("name"), "chapter": ch["chapter"], "event": ev["event"], "added": added,
            "newChapter": new_chapter, "newEvent": new_event, "backup": backup}


def generate_command(project: str) -> tuple[str, str]:
    """(command, folder) for voice-tools to make the voices of new and changed lines."""
    _, data = _load(project)
    name = str(data.get("name")).replace("'", "''")
    return f"& '{os.path.join(VOICE_TOOLS, 'voice.bat')}' generate --project '{name}'", VOICE_TOOLS
