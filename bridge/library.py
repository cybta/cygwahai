"""Searches Cygwah's offline docs library (docs/library.db, built by docs/build_index.py).

A question is turned into search words (common words dropped), SQLite FTS5 ranks
the sections with BM25 (title and heading count more than body text), a source
the question names (Tailwind, TypeScript) is preferred, and the best sections are
returned up to a size the page asks for, so they fit Cygwah's memory.
"""
import os
import re
import sqlite3

DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "library.db")

STOP = set("""a an the is are was were be been to of in on for and or with how what why do does did
i you it this that these those my me can should would could please make write create use using used
show give way which when where vs versus into from by as at about tell explain example examples code
want need like just some any all more most best good better simple simply also not no yes if then than
there here have has had will want lets one two your our their its so but up out do don't doesn't
work works working help thing things something difference differences between compare comparison""".split())
# The parts of a page that explain it, as opposed to edge cases further down.
MAIN_HEADINGS = {"", "description", "syntax", "overview", "introduction", "basic usage", "examples"}

PREFER = [
    (re.compile(r"\barduino\b|digitalwrite|analogread|pinmode", re.I), "Arduino"),
    (re.compile(r"\bc#|\bcsharp\b|\blinq\b", re.I), "C#"),
    (re.compile(r"\bc\+\+|\bcpp\b|std::", re.I), "C++"),
    (re.compile(r"\bpython\b", re.I), "Python"),
    (re.compile(r"\bsql(ite)?\b|\bselect\b.+\bfrom\b|\b(inner|left) join\b|\bgroup by\b", re.I), "SQLite"),
    (re.compile(r"\bgodot|\bgdscript|\bgd\b|characterbody|\bnode2d\b|\bnode3d\b|_physics_process|_ready\b|@onready|@export", re.I), "Godot"),
    (re.compile(r"\btailwind|\btw\b", re.I), "Tailwind"),
    (re.compile(r"\btypescript|\bts\b|\btsconfig|\binterface\b|\bgeneric", re.I), "TypeScript"),
]


def ready() -> bool:
    return os.path.exists(DB)


def _terms(q: str) -> list[str]:
    seen, out = set(), []
    for w in re.findall(r"[A-Za-z_$@:][\w$:@./-]*[\w)]|[A-Za-z]{2,}", q):
        w = w.strip(".-/").lower()
        if len(w) < 2 or w in STOP or w in seen:
            continue
        seen.add(w)
        out.append(w.replace('"', ""))
        if w.startswith("@"):                     # GDScript annotations: @export, @onready, @tool…
            out += [x for x in ("annotation", "annotations", w[1:] + "ed" if w == "@export" else "") if x and x not in seen]
    return out[:14]


def search(q: str, max_chars: int = 4000, k: int = 4, notebook_too: bool = True, source: str | None = None) -> list[dict]:
    terms = _terms(q)
    if not terms or not ready():
        return []
    prefer = next((src for rx, src in PREFER if rx.search(q)), None)
    match = " OR ".join(f'"{t}"' for t in terms)
    with sqlite3.connect(f"file:{DB}?mode=ro", uri=True) as db:
        rows = db.execute(
            "SELECT title, heading, body, source, ref, bm25(docs, 8.0, 4.0, 1.0) FROM docs "
            "WHERE docs MATCH ? AND (? IS NULL OR source = ?) ORDER BY 6 LIMIT 80", (match, source, source)).fetchall()
    lesson = None
    if notebook_too:
        # His own verified lessons (study mode). Their scores come from a much smaller index,
        # so they can't compete with the docs on score: the best lesson whose title shares
        # at least 2 words with the question (or 1, for a one-word question) gets the first place.
        import notebook
        need = 1 if len(terms) == 1 else 2
        same = lambda t, w: t == w or (min(len(t), len(w)) >= 4 and (w.startswith(t) or t.startswith(w)))  # noqa: E731
        for r in notebook.search(match):
            words = set(re.findall(r"[\w$]+", r[0].lower()))        # "narrow" matches "narrowing"
            if sum(1 for t in terms if any(same(t, w) for w in words)) >= need:
                lesson = r
                break
    quoted_error = bool(re.search(r"\b[A-Z]\w*Error\b", q))

    def rank(r):
        title = r[0].lower()
        # A page named after what was asked ("Using the Fetch API", "Array.prototype.reduce()")
        # beats one that only mentions it.
        in_title = sum(1 for t in terms if re.search(r"(?<![\w-])" + re.escape(t) + r"(?![\w-])", title))
        main = in_title and r[1].strip().lower() in MAIN_HEADINGS
        # "@export" (the annotation) isn't about exporting the game for a platform.
        if "@export" in q and r[0].startswith("Exporting"):
            return r[5] + 20.0
        # MDN's error-message pages only help when an error is quoted (TypeError, SyntaxError…).
        if re.match(r"\w*Error: ", r[0]) and not quoted_error:
            return r[5] + 8.0
        # Naming a source ("in Tailwind") outweighs everything else.
        return r[5] - (12.0 if r[3] == prefer else 0.0) - 5.0 * min(in_title, 2) - (3.0 if main else 0.0)

    ranked = ([lesson] if lesson else []) + sorted(rows, key=rank)
    out, used, pages = [], 0, set()
    for title, heading, body, source, ref, score in ranked:
        if ref in pages:
            continue                                  # one section per page, more variety
        room = max_chars - used
        if room < 300:
            break
        text = body if len(body) <= room else body[:room].rsplit("\n", 1)[0] + "\n…"
        out.append({"title": title, "heading": heading, "text": text, "source": source,
                    "ref": ref, "score": round(score, 2)})
        pages.add(ref)
        used += len(text) + 80
        if len(out) >= k:
            break
    return out
