"""Builds docs/library.db: a full-text index of docs/raw (from fetch_docs.py).

    python docs\\build_index.py

Each page is cleaned (MDN macros, MDX components, links) and cut into sections at
its ## / ### headings, so a search returns the one relevant part of a page, small
enough to fit Cygwah's memory. SQLite FTS5 with English stemming does the search.
"""
import os
import re
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
DB = os.path.join(HERE, "library.db")
MAX_CHUNK = 1600
MIN_CHUNK = 120
# Sections that are only links or tables of browser versions: useless as answers.
SKIP_HEADINGS = {"see also", "specifications", "browser compatibility", "related topics", "related"}
# Old or noisy TypeScript folders: release notes crowd out the handbook in searches.
SKIP_DIRS = {os.path.join("typescript", "release-notes"), os.path.join("typescript", "handbook-v1")}

SOURCES = {
    "mdn": ("MDN", "https://developer.mozilla.org/en-US/docs/Web/"),
    "typescript": ("TypeScript", "https://www.typescriptlang.org/docs/"),
    "tailwind": ("Tailwind", "https://tailwindcss.com/docs/"),
}


# ---------- Cleaning ----------
def front_matter(text: str) -> tuple[dict, str]:
    meta = {}
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            k, _, v = line.partition(":")
            if v.strip():
                meta[k.strip()] = v.strip().strip("\"'")
        text = text[m.end():]
    return meta, text


MACRO = re.compile(r"\{\{\s*([\w-]+)\s*(?:\((.*?)\))?\s*\}\}", re.S)
LINK_MACROS = {"jsxref", "domxref", "cssxref", "glossary", "httpheader", "httpstatus", "httpmethod",
               "svgelement", "svgattr", "htmlattrxref", "event", "rfc", "jsxref2", "deprecated_inline"}


def _macro(m: re.Match) -> str:
    name = m.group(1).lower()
    args = re.findall(r'"([^"]*)"|\'([^\']*)\'', m.group(2) or "")
    args = [a or b for a, b in args]
    if name == "htmlelement" and args:
        return f"<{args[0]}>"
    if name in LINK_MACROS and args:
        return args[1] if len(args) > 1 and args[1] else args[0]
    return ""                      # sidebars, compat tables, interactive examples…


def clean_mdn(text: str) -> str:
    text = MACRO.sub(_macro, text)
    text = re.sub(r"^## (Specifications|Browser compatibility)\s*$", "", text, flags=re.M)
    return text


def clean_mdx(text: str) -> tuple[dict, str]:
    meta = {}
    for k in ("title", "description"):
        m = re.search(rf'^export const {k}\s*=\s*["`\'](.*?)["`\'];?\s*$', text, re.M)
        if m:
            meta[k] = m.group(1)
    text = re.sub(r"^import\s[\s\S]*?\sfrom\s+[\"'][^\"']+[\"'];?\s*$", "", text, flags=re.M)
    text = re.sub(r"^export\s.*$", "", text, flags=re.M)
    # Live previews: JSX noise; the real code follows them in a ```html block.
    text = re.sub(r"<Example\b.*?</Example>", "", text, flags=re.S)
    # Utility tables: <ApiTable rows={[["flex", "display: flex;"], …]} /> -> "flex: display: flex;"
    def table(m):
        rows = re.findall(r'\[\s*"([^"]+)"\s*,\s*"([^"]*)"\s*\]', m.group(0))
        return "\n".join(f"- `{a}`: `{b}`" for a, b in rows)
    text = re.sub(r"<ApiTable\b.*?/>", table, text, flags=re.S)
    text = re.sub(r"</?[A-Z][\w.]*\b[^>]*?/?>", "", text)          # other JSX components
    text = re.sub(r"\{/\*.*?\*/\}", "", text, flags=re.S)           # MDX comments
    return meta, text


def common(text: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)                # images
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)            # links -> their text
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ---------- Cutting into sections ----------
def sections(text: str):
    """Yields (heading, body) at ## / ### headings, never inside code blocks."""
    head, buf, fence = "", [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"^(#{2,3})\s+(.*)", line)
        if m:
            yield head, "\n".join(buf).strip()
            head, buf = m.group(2).strip(), []
        else:
            buf.append(line)
    yield head, "\n".join(buf).strip()


def split_long(body: str):
    if len(body) <= MAX_CHUNK:
        yield body
        return
    part = ""
    for para in re.split(r"\n\s*\n", body):
        if part and len(part) + len(para) > MAX_CHUNK:
            yield part
            part = ""
        part = f"{part}\n\n{para}" if part else para
        while len(part) > MAX_CHUNK * 1.5:          # one giant block (long code sample)
            yield part[:MAX_CHUNK]
            part = part[MAX_CHUNK:]
    if part:
        yield part


# ---------- Pages ----------
def pages():
    for src in SOURCES:
        root = os.path.join(RAW, src)
        for dirpath, _, names in os.walk(root):
            rel_dir = os.path.relpath(dirpath, RAW)
            if any(rel_dir == d or rel_dir.startswith(d + os.sep) for d in SKIP_DIRS):
                continue
            for n in names:
                if n.endswith((".md", ".mdx")):
                    yield src, os.path.join(dirpath, n), os.path.relpath(os.path.join(dirpath, n), root)


def read_page(src: str, path: str, rel: str):
    text = open(path, encoding="utf-8", errors="replace").read()
    meta, text = front_matter(text)
    if src == "mdn":
        text = clean_mdn(text)
        slug = meta.get("slug", rel.replace("\\", "/").rsplit("/", 1)[0])
        ref = "https://developer.mozilla.org/en-US/docs/" + slug
    elif src == "tailwind":
        m2, text = clean_mdx(text)
        meta.update(m2)
        ref = SOURCES[src][1] + os.path.splitext(os.path.basename(rel))[0]
    else:
        ref = SOURCES[src][1] + os.path.splitext(rel.replace("\\", "/"))[0]
    title = meta.get("title") or os.path.splitext(os.path.basename(rel))[0].replace("-", " ")
    if meta.get("description"):
        text = meta["description"] + "\n\n" + text
    return title, ref, common(text)


def main():
    if not os.path.isdir(RAW):
        sys.exit("No docs/raw folder: run docs\\fetch_docs.py first.")
    t0 = time.time()
    tmp = DB + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    db = sqlite3.connect(tmp)
    db.execute("CREATE VIRTUAL TABLE docs USING fts5(title, heading, body, source UNINDEXED, "
               "ref UNINDEXED, tokenize='porter unicode61')")
    counts = {}
    rows = []
    for src, path, rel in pages():
        title, ref, text = read_page(src, path, rel)
        for heading, body in sections(text):
            if heading.strip().lower() in SKIP_HEADINGS:
                continue
            for part in split_long(body):
                if len(part) >= MIN_CHUNK:
                    rows.append((title, heading, part, SOURCES[src][0], ref))
                    counts[src] = counts.get(src, 0) + 1
        if len(rows) > 5000:
            db.executemany("INSERT INTO docs VALUES (?,?,?,?,?)", rows)
            rows = []
    db.executemany("INSERT INTO docs VALUES (?,?,?,?,?)", rows)
    db.execute("INSERT INTO docs(docs) VALUES ('optimize')")
    db.commit()
    db.close()
    os.replace(tmp, DB)
    size = os.path.getsize(DB) / 1e6
    print(f"Indexed {sum(counts.values())} sections {counts} in {time.time() - t0:.0f} s -> {DB} ({size:.0f} MB)")


if __name__ == "__main__":
    main()
