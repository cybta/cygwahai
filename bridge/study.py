"""Study mode: Cygwah teaches himself web development for a set time, then stops.

Each lesson:
  1. pick the topic he knows least (notebook/syllabus.json + progress.json)
  2. read the real docs about it (docs/library.db)
  3. write a lesson in his own words and an exercise with a solution that checks itself
  4. run the solution in the sandbox (bridge/sandbox.py); if it fails, show him the
     error and let him fix it, up to MAX_ATTEMPTS times
  5. save the lesson to notebook/lessons/: "verified" only if the checks passed.
     HTML, CSS and Tailwind lessons are saved as notes ("not tested"): running code
     can't check how a page looks.
At the end (time up, or Stop) a report goes to notebook/reports/.
It talks to KoboldCpp directly, so it keeps going with the chat page closed.
"""
import json
import re
import os
import shutil
import subprocess
import threading
import time
import urllib.request

import library
import notebook
import sandbox

KOBOLD = "http://127.0.0.1:5001"
MAX_ATTEMPTS = 3
_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))

SYSTEM = ("You are Cygwah, a local AI studying programming to get better at it. You write short, correct "
          "lessons in your own words based on the documentation you are given, and you prove what you learned with "
          "code. Be precise: if the docs and your memory disagree, the docs win.")

TESTED_FORMAT = """Write exactly these three sections:

## Lesson
5 to 10 sentences in your own words: what it is, when to use it, one common mistake.

## Exercise
One sentence: a small practical task about this topic.

## Solution
One ```ts code block: a self-contained TypeScript file that solves the exercise and checks itself.
Start it with `import assert from 'node:assert';`, check real results with assert.strictEqual or
assert.deepStrictEqual (at least 3 checks), and end with console.log('PASS'). No other imports, no DOM,
no network, no files, nothing that waits more than 1 second. Don't copy these instructions into the code."""

GD_FORMAT = """Write exactly these three sections:

## Lesson
5 to 10 sentences in your own words about this Godot 4 GDScript feature: what it is, when to use it, one common mistake.

## Exercise
One sentence: a small practical task about this topic (logic only: no scenes, no nodes on screen).

## Solution
One ```gdscript code block: a complete Godot 4 script that runs on its own and checks itself. Use exactly this shape:
```gdscript
extends SceneTree

func check(ok: bool, what: String) -> void:
	if not ok:
		printerr("FAIL: " + what)

func _init() -> void:
	# solve the exercise here, then check real results (at least 3 checks):
	check(1 + 1 == 2, "adds")
	print("PASS")
	quit()
```
Use tabs for indentation, Godot 4 syntax only (no Godot 3 like yield or onready var), and don't use files,
the network, OS.execute, load() or preload()."""

SQL_FORMAT = """Write exactly these three sections:

## Lesson
5 to 10 sentences in your own words about this SQL feature (SQLite dialect): what it is, when to use it, one common mistake.

## Exercise
One sentence: a small practical task about this topic.

## Solution
One ```sql code block: a complete SQLite script that runs on an empty database and checks itself. Use exactly this shape:
```sql
CREATE TABLE item (id INTEGER PRIMARY KEY, name TEXT, price INTEGER);
INSERT INTO item (name, price) VALUES ('pen', 2), ('book', 12);

-- solve the exercise here

CREATE TABLE checks (ok INTEGER NOT NULL CHECK (ok = 1));
-- one line per check, at least 3, each comparing a real query result with the expected value:
INSERT INTO checks SELECT (SELECT count(*) FROM item WHERE price > 5) = 1;
SELECT 'PASS';
```
Use your own tables that fit the exercise. Create every table you use. No ATTACH, no dot commands."""

PY_FORMAT = """Write exactly these three sections:

## Lesson
5 to 10 sentences in your own words: what it is, when to use it, one common mistake.

## Exercise
One sentence: a small practical task about this topic.

## Solution
One ```python code block: a self-contained Python 3 program that solves the exercise and checks itself with at
least 3 assert statements on real results, and ends with print('PASS'). Standard library only, no input(),
no files, no network, no other programs."""

CPP_FORMAT = """Write exactly these three sections:

## Lesson
5 to 10 sentences in your own words: what it is, when to use it, one common mistake.

## Exercise
One sentence: a small practical task about this topic.

## Solution
One ```cpp code block: a complete C++17 program that solves the exercise and checks itself with at least 3
assert() checks on real results. Include <cassert> and <iostream> and every other header you use, and end
main with std::cout << "PASS" << std::endl; Standard library only, no input, no files, no network."""

# Areas whose docs are searched on their own (MDN is so big it would crowd them out).
DOC_SOURCE = {"SQL": "SQLite", "Python": "Python", "C++": "C++", "C#": "C#", "Arduino": "Arduino"}
# area -> (the sandbox's language, the code block's name)
RUNS = {"GDScript": ("gdscript", "gdscript"), "SQL": ("sql", "sql"), "Python": ("python", "python"), "C++": ("cpp", "cpp")}

NOTES_FORMAT = """Write exactly these two sections:

## Lesson
6 to 12 sentences in your own words: what it is, when to use it, one common mistake.

## Example
```{lang}
(one short, correct, modern example)
```"""


# A solution must actually use what the lesson is about: when an enum version failed,
# he once "fixed" it by replacing the enum with plain constants. Checked by keyword.
MUST_USE = [
    (r"INNER JOIN", r"(?i)\bjoin\b"), (r"GROUP BY", r"(?i)\bgroup\s+by\b"), (r"subqueries", r"(?i)\(\s*select\b"),
    (r"table expressions|recursive queries", r"(?i)\bwith\b"), (r"window functions", r"(?i)\bover\b"),
    (r"upsert", r"(?i)\bon\s+conflict\b"), (r"foreign keys", r"(?i)\breferences\b"), (r"EXPLAIN", r"(?i)\bexplain\b"),
    (r"^transactions", r"(?i)\bbegin\b"), (r"^views", r"(?i)\bcreate\s+view\b"), (r"^triggers", r"(?i)\btrigger\b"),
    (r"COALESCE", r"(?i)\bcoalesce\b"), (r"CASE expressions", r"(?i)\bcase\b"),
    (r"\benums?\b", r"\benum\b"), (r"\bmatch\b", r"\bmatch\b"), (r"\bsignals?\b", r"\bsignal\b"),
    (r"\bawait\b|coroutine", r"\bawait\b"), (r"lambda|callable", r"\bfunc\s*\("), (r"\bstatic\b", r"\bstatic\b"),
    (r"inner classes|class_name", r"\bclass(_name)?\b"), (r"setters|getters", r"\b(set|get)\s*[(:=]"),
    (r"typed arrays", r"Array\["), (r"dictionar", r"\{"), (r"vector2", r"Vector[23]"),
    (r"\bgenerics?\b", r"<\s*[A-Z]\w*"), (r"satisfies", r"\bsatisfies\b"), (r"as const", r"\bas const\b"),
    (r"keyof", r"\bkeyof\b"), (r"discriminated unions", r"\bkind\b|\btype\s*:\s*['\"]"), (r"\bnever\b", r"\bnever\b"),
    (r"generators", r"function\s*\*|\byield\b"), (r"classes and private", r"#\w+"), (r"map and set", r"\bnew (Map|Set)\b"),
]


def _misses_topic(topic: str, code: str, area: str = "") -> str | None:
    if area in ("Python", "C++"):       # the keywords below are JavaScript, GDScript and SQL ones
        return None
    for topic_rx, code_rx in MUST_USE:
        if re.search(topic_rx, topic, re.I) and not re.search(code_rx, code):
            return f"the solution doesn't use what the lesson is about ({topic})"
    return None


def _post(path: str, body: dict, timeout: float = 900) -> dict:
    req = urllib.request.Request(KOBOLD + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with _direct.open(req, timeout=timeout) as r:
        return json.load(r)


def _get(path: str) -> dict:
    with _direct.open(KOBOLD + path, timeout=10) as r:
        return json.load(r)


def _section(text: str, name: str) -> str:
    m = re.search(rf"^##\s*{name}\s*$([\s\S]*?)(?=^##\s|\Z)", text, re.M | re.I)
    return m.group(1).strip() if m else ""


def _code(text: str) -> tuple[str, str]:
    m = re.search(r"```(\w*)[^\n]*\n([\s\S]*?)```", text)
    return (m.group(2), (m.group(1) or "ts").lower()) if m else ("", "ts")


def _why(output: str) -> str:
    """The reason a run failed, in one line: 'AssertionError: 7 !== 6', 'ReferenceError: x is not defined'."""
    lines = [l.strip() for l in output.splitlines() if l.strip()]
    gd = next((l for l in lines if re.match(r"^(SCRIPT ERROR|FAIL|Not run)\b", l)), None)   # Godot
    if gd:
        return gd[:240]
    for i, l in enumerate(lines):
        m = re.match(r"^(?:Uncaught )?(\w*Error)(?: \[\w+\])?:\s*(.*)$", l)
        if m:
            detail = m.group(2)
            if m.group(1) == "AssertionError":      # Node puts "7 !== 6" on a later line
                cmp = next((x for x in lines[i + 1:i + 8] if re.search(r"!==|!=|deepStrictEqual|\+ actual|- expected", x)), "")
                detail = (detail + " " + cmp).strip()
            return f"{m.group(1)}: {detail}"[:240]
    if "stopped: ran longer" in output:
        return "the code never finished (endless loop or a long wait)"
    if "PASS" not in output:
        return "the code ran but never printed PASS (checks missing or not reached)"
    return (lines[-1] if lines else "the checks didn't pass")[:240]


def _rules() -> str:
    """"lesson_rules" from schedule.json: how every lesson should be written."""
    path = os.environ.get("CYGWAH_SCHEDULE") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "schedule.json")
    try:
        with open(path, encoding="utf-8") as f:
            rules = [str(r) for r in json.load(f).get("lesson_rules", [])]
    except (OSError, ValueError, AttributeError, TypeError):
        return ""
    return "\n\nRules for every lesson:\n" + "\n".join(f"- {r}" for r in rules) if rules else ""


class Study:
    def __init__(self):
        self.lock = threading.Lock()
        self.thread = None
        self.stop_flag = threading.Event()
        self.state = {"running": False}

    # ---------- control ----------
    def start(self, minutes: float, focus: list[str]) -> dict:
        with self.lock:
            if self.state.get("running"):
                return self.status()
            notebook.ensure()
            minutes = max(5.0, min(float(minutes), 12 * 60.0))
            now = time.time()
            self.stop_flag.clear()
            self.state = {"running": True, "started": now, "ends": now + minutes * 60, "minutes": minutes,
                          "focus": focus or [], "topic": None, "step": "starting", "lessons": [], "log": [],
                          "report": None, "error": None, "id": str(int(now))}
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()
            return self.status()

    def stop(self) -> dict:
        self.stop_flag.set()
        try:
            _post("/api/extra/abort", {}, timeout=5)      # stop the reply being written right now
        except Exception:
            pass
        return self.status()

    def status(self) -> dict:
        s = dict(self.state)
        s["log"] = s.get("log", [])[-12:]
        s["left"] = max(0, round(s.get("ends", 0) - time.time())) if s.get("running") else 0
        s["notebook"] = notebook.stats()
        return s

    def _log(self, text: str):
        self.state["log"].append(time.strftime("%H:%M ") + text)
        print("[study]", text, flush=True)

    def _time_up(self) -> bool:
        return self.stop_flag.is_set() or time.time() >= self.state["ends"]

    # ---------- the loop ----------
    def _run(self):
        # On a Mac, don't let it fall asleep from being idle while he studies (closing the lid
        # still does). -w: ends with this server, even if it's killed.
        awake = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())]) if shutil.which("caffeinate") else None
        try:
            info = _get("/api/v1/model")
            self.model = info.get("result", "model").replace("koboldcpp/", "")
            self.ctx = int(_get("/api/extra/true_max_context_length").get("value", 4096))
            self._log(f"Studying for {self.state['minutes']:.0f} min with {self.model}")
            done = set()
            while not self._time_up():
                topic = self._next_topic(done)
                if not topic:
                    self._log("Every topic in the syllabus has a verified lesson. Starting another round.")
                    done.clear()
                    topic = self._next_topic(done)
                done.add(notebook._key(topic))
                self._lesson(topic)
        except Exception as e:                            # KoboldCpp closed, etc.
            self.state["error"] = f"{type(e).__name__}: {e}"
            self._log("Stopped: " + self.state["error"])
        finally:
            self.state["report"] = self._report()
            self.state["running"] = False
            self.state["step"] = "finished"
            if awake:
                awake.terminate()

    def _next_topic(self, done: set) -> dict | None:
        focus = [f.lower() for f in self.state["focus"]]
        topics = [t for t in notebook.syllabus() if not focus or t["area"].lower() in focus]
        prog = notebook.progress()
        fresh = [t for t in topics if notebook._key(t) not in done]
        if not fresh:
            return None
        # Least-known first: fewest verified lessons, then fewest lessons, then syllabus order.
        turns = lambda t: sum(k.startswith(t["area"] + ":") for k in done)  # noqa: E731
        score = lambda t: (turns(t), prog.get(notebook._key(t), {}).get("verified", 0), prog.get(notebook._key(t), {}).get("lessons", 0))  # noqa: E731
        return min(fresh, key=score)

    def _ask(self, messages: list[dict], max_tokens: int) -> str:
        r = _post("/v1/chat/completions", {"messages": messages, "max_tokens": max_tokens,
                                          "temperature": 0.4, "top_p": 0.9})
        return r["choices"][0]["message"]["content"]

    def _lesson(self, t: dict):
        key = notebook._key(t)
        self.state.update(topic=key, step="reading the docs")
        self._log(f"Lesson: {key}")
        reply_tokens = 1400 if self.ctx >= 8000 else 1000
        room = max(1200, min(5000, int((self.ctx - reply_tokens - 900) * 3.2 * 0.6)))
        refs = library.search(t["topic"] if t["area"] in DOC_SOURCE else f"{t['area']} {t['topic']}", max_chars=room, k=3, notebook_too=False, source=DOC_SOURCE.get(t["area"]))
        docs = "\n\n".join(f"[{r['source']}: {r['title']} > {r['heading']}]\n{r['text']}" for r in refs) or "(no docs found)"
        past = notebook.recent_mistakes(5)
        warn = ("\n\nMistakes you made before (don't repeat them):\n" + "\n".join(f"- {m}" for m in past)) if past else ""
        gd = t["area"] == "GDScript"
        sql = t["area"] == "SQL"
        own = {"Python": PY_FORMAT, "C++": CPP_FORMAT}.get(t["area"]) if t["tested"] else None
        fmt = own or (SQL_FORMAT if sql else GD_FORMAT if gd else None) or (TESTED_FORMAT if t["tested"] else NOTES_FORMAT.format(
            lang={"HTML": "html", "CSS": "css", "Godot": "gdscript", "C#": "csharp", "Arduino": "cpp",
                 "Python": "python", "C++": "cpp"}.get(t["area"], "html")))
        messages = [{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": f"Topic: {t['area']}: {t['topic']}\n\nDocumentation:\n{docs}{warn}\n\n{fmt}{_rules()}"}]
        self.state["step"] = "writing the lesson"
        reply = self._ask(messages, reply_tokens)
        lesson = _section(reply, "Lesson") or reply.split("##")[0].strip()
        exercise = _section(reply, "Exercise")
        code, lang = _code(_section(reply, "Solution") or _section(reply, "Example") or reply)
        mistakes, verified, output, attempts = [], None, "", 1

        if t["tested"]:
            verified = False
            while True:
                self.state["step"] = f"running the solution (try {attempts})"
                run_lang, block = RUNS.get(t["area"], (lang if lang in sandbox.EXT else "ts", "ts"))
                r = sandbox.run(code, run_lang, timeout=10) if code else \
                    {"ok": False, "output": f"There was no ```{block} code block in the Solution section."}
                output = r["output"]
                dodged = _misses_topic(t["topic"], code, t["area"])
                if r["ok"] and "PASS" in output and not dodged:
                    verified = True
                    break
                if r["ok"] and dodged:
                    output += f"\n\nThe code ran, but {dodged}: it must demonstrate {t['topic']} itself."
                mistakes.append(dodged if r["ok"] and dodged else _why(output))
                if attempts >= MAX_ATTEMPTS or self._time_up():
                    break
                attempts += 1
                self.state["step"] = f"fixing the solution (try {attempts})"
                self._log(f"  failed, fixing: {mistakes[-1][:90]}")
                again = ("Send the complete corrected ## Solution section (the whole ```gdscript file: extends SceneTree, "
                         "work in _init(), print('PASS') then quit())." if gd else
                         "Send the complete corrected ## Solution section (the whole ```sql script, with its checks, ending "
                         "with SELECT 'PASS';)." if sql else
                         f"Send the complete corrected ## Solution section (the whole ```{block} program). It must print PASS at the end."
                         if t["area"] in ("Python", "C++") else
                         "Send the complete corrected ## Solution section (the whole ```ts file). It must end with console.log('PASS').")
                messages += [{"role": "assistant", "content": reply},
                             {"role": "user", "content": "I ran your Solution and it failed:\n" +
                              "\n".join(output.splitlines()[-25:]) + "\n\n" + again +
                              f" Fix the cause, but keep using {t['topic']}: don't remove the feature the lesson is about."}]
                reply = self._ask(messages, reply_tokens)
                new_code, new_lang = _code(_section(reply, "Solution") or reply)
                if new_code:
                    code, lang = new_code, new_lang
            lang = RUNS.get(t["area"], (None, lang))[1]
            for m in mistakes:                  # also the ones he fixed: they're worth remembering
                notebook.add_mistake(t, m)

        path = notebook.save_lesson(t, lesson, exercise, code, lang, verified, attempts, mistakes, output, self.model)
        notebook.record(t, verified=bool(verified), failed=verified is False)
        mark = "✅ verified" if verified else "📖 notes" if verified is None else "❌ not verified"
        self.state["lessons"].append({"topic": key, "result": mark, "attempts": attempts, "file": path})
        self._log(f"  {mark} after {attempts} tr{'y' if attempts == 1 else 'ies'}")

    def _report(self) -> str:
        s = self.state
        ls = s.get("lessons", [])
        took = (time.time() - s.get("started", time.time())) / 60
        v = sum("verified" in l["result"] and "not" not in l["result"] for l in ls)
        nv = sum("not verified" in l["result"] for l in ls)
        notes = sum("notes" in l["result"] for l in ls)
        lines = [f"# Study session {time.strftime('%Y-%m-%d %H:%M')}", "",
                 f"- Studied for {took:.0f} of {s.get('minutes', 0):.0f} minutes with {getattr(self, 'model', '?')}",
                 f"- Lessons: {len(ls)}: ✅ {v} verified, ❌ {nv} not verified, 📖 {notes} notes (not testable)"]
        if s.get("error"):
            lines.append(f"- Ended early: {s['error']}")
        if self.stop_flag.is_set():
            lines.append("- Stopped by you")
        lines += ["", "## Lessons", ""] + [f"- {l['result']}: {l['topic']} ({l['attempts']} tr{'y' if l['attempts'] == 1 else 'ies'})"
                                         for l in ls]
        text = "\n".join(lines) + "\n"
        name = time.strftime("%Y-%m-%d_%H%M") + "_report.md"
        try:
            with open(f"{notebook.REPORTS}/{name}", "w", encoding="utf-8") as f:
                f.write(text)
        except OSError:
            pass
        return text


STUDY = Study()
