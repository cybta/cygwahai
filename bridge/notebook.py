"""Cygwah's notebook: what he learned in study mode, as files you can read and edit.

notebook/
  syllabus.json        what to study (edit it: add, remove or reorder topics)
  lessons/*.md         one file per lesson: the lesson, the exercise, the code, whether
                       it was verified by running it, and the mistakes made on the way
  mistakes.md          one line per mistake, newest last
  progress.json        per topic: lessons, verified, failed
  reports/*.md         a summary at the end of each study session
  notebook.db          search index over lessons/ (rebuilt from the files if deleted)
Delete a lesson file and run rebuild_index() (or delete notebook.db) to forget it.
"""
import json
import os
import re
import sqlite3
import sys
import threading
import time

LCLAI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NB = os.environ.get("CYGWAH_NOTEBOOK") or os.path.join(LCLAI, "notebook")   # override: tests only
LESSONS = os.path.join(NB, "lessons")
REPORTS = os.path.join(NB, "reports")
DB = os.path.join(NB, "notebook.db")
MISTAKES = os.path.join(NB, "mistakes.md")
PROGRESS = os.path.join(NB, "progress.json")
SYLLABUS = os.path.join(NB, "syllabus.json")
_lock = threading.Lock()

TESTED_AREAS = {"JavaScript", "TypeScript", "GDScript", "SQL"}   # code he can prove by running it (sandbox.py)
if sys.platform == "darwin":                                     # macrun.py needs macOS
    TESTED_AREAS |= {"Python", "C++"}

DEFAULT_SYLLABUS = {
    "JavaScript": ["let, const and block scope", "arrow functions and this", "closures", "array map, filter and reduce",
                   "destructuring and spread", "optional chaining and nullish coalescing", "template literals",
                   "classes and private fields", "promises", "async and await", "error handling with try/catch",
                   "Map and Set", "iterators and generators", "JSON parse and stringify", "Intl number and date formatting",
                   "regular expressions", "string methods", "sorting with a compare function", "debounce and throttle",
                   "timers and the event loop", "structuredClone and immutability", "Object.groupBy and Array.from"],
    "TypeScript": ["type inference and annotations", "interfaces vs type aliases", "union and intersection types",
                   "narrowing and type guards", "generics", "generic constraints", "utility types Partial Pick Omit Record",
                   "keyof and typeof", "mapped types", "discriminated unions", "as const and readonly",
                   "the satisfies operator", "unknown vs any", "never and exhaustive checks", "function overloads",
                   "enums vs union of literals"],
    "HTML": ["semantic elements", "forms and validation attributes", "accessible labels, alt text and aria",
             "the head, meta viewport and SEO basics", "responsive images with srcset", "the dialog element", "tables"],
    "CSS": ["the box model and box-sizing", "flexbox", "grid layout", "custom properties", "media queries",
            "container queries", "positioning", "transitions and animations", "specificity and cascade layers",
            "modern selectors :has and :is"],
    "Tailwind": ["v4 setup with @import", "theme variables with @theme", "responsive variants", "dark mode",
                 "flex and grid utilities", "spacing and sizing", "hover, focus and other states", "arbitrary values",
                 "custom utilities with @utility", "container queries"],
    # SQL: SQLite's dialect, verified by running it on an empty in-memory database.
    "SQL": ["SELECT, WHERE and ORDER BY", "INNER JOIN and LEFT JOIN", "GROUP BY and HAVING", "aggregate functions",
            "subqueries and EXISTS", "common table expressions with WITH", "recursive queries", "window functions",
            "INSERT, UPDATE and DELETE", "upsert with ON CONFLICT", "primary keys and foreign keys",
            "constraints CHECK, UNIQUE and NOT NULL", "indexes and EXPLAIN QUERY PLAN", "transactions", "views",
            "triggers", "NULL handling with COALESCE", "CASE expressions", "date and time functions"],
    "Python": ["list, dict and set comprehensions", "f-strings and string methods", "functions, *args and **kwargs",
               "lambdas, map, filter and sorted", "classes and dataclasses", "inheritance and dunder methods",
               "iterators and generators", "decorators", "context managers with with", "exceptions",
               "collections Counter, defaultdict and deque", "itertools", "type hints", "enum", "json module",
               "regular expressions with re", "datetime", "asyncio"],
    "C++": ["variables, auto and references", "std::vector and range-for", "std::string", "std::map and std::unordered_map",
            "functions and overloading", "classes, constructors and destructors", "RAII and smart pointers",
            "move semantics", "const correctness", "templates", "lambdas", "STL algorithms", "std::optional",
            "exceptions", "virtual functions and polymorphism", "operator overloading", "enum class"],
    "C#": ["types, var and nullable reference types", "classes, records and structs", "properties",
           "interfaces", "generics", "collections List and Dictionary", "LINQ", "async and await", "exceptions",
           "delegates and events", "lambda expressions", "pattern matching and switch expressions",
           "using and IDisposable", "string interpolation"],
    "Arduino": ["setup and loop", "pinMode, digitalWrite and digitalRead", "analogRead and analogWrite (PWM)",
                "timing with millis instead of delay", "Serial communication", "buttons and debouncing",
                "interrupts", "tone and buzzers", "map and constrain", "the Servo library", "I2C with Wire", "SPI",
                "EEPROM", "data types and memory limits"],
    # GDScript: the language, verified by running it in Godot 4.8 (headless).
    "GDScript": ["typed variables and type inference", "arrays and typed arrays", "dictionaries",
                 "functions, default arguments and return types", "match statements", "enums",
                 "lambdas and Callables (map, filter, reduce)", "classes, inner classes and class_name",
                 "static functions and constants", "signals: declare, connect and emit", "await and coroutines",
                 "string formatting and string methods", "Vector2 and Vector3 math", "random numbers and seeding",
                 "setters, getters and properties", "error handling and assertions", "sorting with custom comparators"],
    # Godot: the engine. Needs a running game to check, so these are notes.
    "Godot": ["nodes, scenes and the scene tree", "_ready, _process and _physics_process", "@export and @onready",
              "input actions and the InputMap", "CharacterBody2D movement", "CharacterBody3D movement",
              "Area2D and collision layers", "RigidBody vs CharacterBody", "Timers and Tweens", "AnimationPlayer",
              "Control nodes and UI layout", "autoloads (singletons)", "resources and custom Resource classes",
              "saving and loading game data", "instancing scenes at runtime", "groups", "raycasts", "the 3D camera"],
}


def ensure():
    os.makedirs(LESSONS, exist_ok=True)
    os.makedirs(REPORTS, exist_ok=True)
    if not os.path.exists(SYLLABUS):
        _write_json(SYLLABUS, DEFAULT_SYLLABUS)
    if not os.path.exists(DB):
        rebuild_index()


def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def syllabus() -> list[dict]:
    data = _read_json(SYLLABUS, DEFAULT_SYLLABUS)
    missing = {a: t for a, t in DEFAULT_SYLLABUS.items() if a not in data}
    if missing and os.path.exists(SYLLABUS):       # new subjects (e.g. Godot) join an existing syllabus
        data.update(missing)
        _write_json(SYLLABUS, data)
    return [{"area": area, "topic": t, "tested": area in TESTED_AREAS} for area, topics in data.items() for t in topics]


def progress() -> dict:
    return _read_json(PROGRESS, {})


def _key(t: dict) -> str:
    return f"{t['area']}: {t['topic']}"


def record(t: dict, verified: bool, failed: bool):
    with _lock:
        p = progress()
        e = p.setdefault(_key(t), {"lessons": 0, "verified": 0, "failed": 0, "last": None})
        e["lessons"] += 1
        e["verified"] += int(verified)
        e["failed"] += int(failed)
        e["last"] = time.strftime("%Y-%m-%d %H:%M")
        _write_json(PROGRESS, p)


def add_mistake(t: dict, text: str):
    line = re.sub(r"\s+", " ", text).strip()[:240]
    with _lock, open(MISTAKES, "a", encoding="utf-8") as f:
        if f.tell() == 0:
            f.write("# Mistakes Cygwah made while studying\n\nNewest last. Delete lines that are wrong.\n\n")
        f.write(f"- {time.strftime('%Y-%m-%d')} **{_key(t)}**: {line}\n")


def recent_mistakes(n: int = 8) -> list[str]:
    try:
        with open(MISTAKES, encoding="utf-8") as f:
            return [l[2:].strip() for l in f if l.startswith("- ")][-n:]
    except OSError:
        return []


def save_lesson(t: dict, lesson: str, exercise: str, code: str, lang: str, verified: bool | None,
                attempts: int, mistakes: list[str], output: str, model: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", f"{t['area']} {t['topic']}".lower()).strip("-")[:60]
    name = f"{time.strftime('%Y-%m-%d_%H%M%S')}_{slug}.md"
    status = "✅ verified: the code ran and its checks passed" if verified else (
        "❌ not verified: the code never passed its checks" if verified is False else "📖 notes: not tested (can't be checked by running code)")
    parts = [f"# {t['area']}: {t['topic']}", "",
             f"- Status: {status}", f"- Attempts: {attempts}", f"- Date: {time.strftime('%Y-%m-%d %H:%M')}",
             f"- Model: {model}", "", "## Lesson", "", lesson.strip(), ""]
    if exercise.strip():
        parts += ["## Exercise", "", exercise.strip(), ""]
    if code.strip():
        parts += ["## Code", "", f"```{lang}", code.strip(), "```", ""]
    if output.strip() and verified is not None:
        parts += ["## Output", "", "```", output.strip()[:1500], "```", ""]
    if mistakes:
        parts += ["## Mistakes on the way", ""] + [f"- {m}" for m in mistakes] + [""]
    path = os.path.join(LESSONS, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    _index_file(path)
    return path


# ---------- Search index ----------
def _connect():
    db = sqlite3.connect(DB)
    db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS notes USING fts5(title, heading, body, source UNINDEXED, "
               "ref UNINDEXED, verified UNINDEXED, tokenize='porter unicode61')")
    return db


def _parse(path: str):
    text = open(path, encoding="utf-8").read()
    title = (re.search(r"^# (.+)$", text, re.M) or [None, os.path.basename(path)])[1]
    verified = "✅" in text.split("## Lesson")[0]
    body = text.split("## Lesson", 1)[-1]
    body = re.sub(r"## Output[\s\S]*?(?=\n## |\Z)", "", body)        # output isn't worth searching
    return title, body.strip(), verified


def _index_file(path: str):
    if not os.path.exists(DB):
        return rebuild_index()
    title, body, verified = _parse(path)
    with _lock, _connect() as db:
        db.execute("INSERT INTO notes VALUES (?,?,?,?,?,?)", (title, "Cygwah's notebook", body[:6000], "Notebook",
                                                             os.path.relpath(path, LCLAI), int(verified)))


def rebuild_index():
    os.makedirs(NB, exist_ok=True)
    with _lock:
        if os.path.exists(DB):
            os.remove(DB)
        with _connect() as db:
            for n in sorted(os.listdir(LESSONS)) if os.path.isdir(LESSONS) else []:
                if n.endswith(".md"):
                    title, body, verified = _parse(os.path.join(LESSONS, n))
                    db.execute("INSERT INTO notes VALUES (?,?,?,?,?,?)", (title, "Cygwah's notebook", body[:6000],
                                                                         "Notebook", f"notebook/lessons/{n}", int(verified)))


def search(match: str, limit: int = 20) -> list[tuple]:
    """Rows shaped like docs search rows: (title, heading, body, source, ref, score). Verified lessons only."""
    if not os.path.exists(DB):
        return []
    try:
        with sqlite3.connect(f"file:{DB}?mode=ro", uri=True) as db:
            return db.execute("SELECT title, heading, body, source, ref, bm25(notes, 8.0, 1.0, 1.0) FROM notes "
                              "WHERE notes MATCH ? AND verified = 1 ORDER BY 6 LIMIT ?", (match, limit)).fetchall()
    except sqlite3.Error:
        return []


def stats() -> dict:
    files = [n for n in os.listdir(LESSONS) if n.endswith(".md")] if os.path.isdir(LESSONS) else []
    p = progress()
    return {"lessons": len(files), "verified": sum(e["verified"] for e in p.values()),
            "topics": len(p), "of": len(syllabus()), "folder": NB}
