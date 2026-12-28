"""Downloads the web-dev reference docs Cygwah looks things up in (run once, online).

    python docs\\fetch_docs.py          then   python docs\\build_index.py

Sources (only the documentation folders are kept, as Markdown):
  - MDN Web Docs (mdn/content): JavaScript, HTML, CSS, Web APIs, HTTP, accessibility,
    the glossary and the "Learn web development" course. Prose CC-BY-SA 2.5, code CC0.
  - TypeScript handbook and reference (microsoft/TypeScript-Website). CC-BY-4.0.
  - Tailwind CSS docs (tailwindlabs/tailwindcss.com). No licence is published for
    them: keep this copy for your own use only, don't share it.
  - Godot docs 4.8 (godotengine/godot-docs): tutorials and the class reference. CC-BY 3.0.
  - SQLite (sqlite.org): the SQL language pages. Public domain.
Everything goes to docs/raw/. Running it again replaces that folder.
"""
import io
import json
import os
import re
import shutil
import sys
import tarfile
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
UA = {"User-Agent": "local-docs-fetcher"}

MDN_TARBALL = "https://codeload.github.com/mdn/content/tar.gz/refs/heads/main"
MDN_KEEP = ("files/en-us/web/javascript/", "files/en-us/web/html/", "files/en-us/web/css/",
            "files/en-us/web/api/", "files/en-us/web/http/", "files/en-us/web/accessibility/",
            "files/en-us/learn_web_development/", "files/en-us/glossary/")


def get(url: str, tries: int = 3):
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120)
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def get_json(url: str):
    with get(url) as r:
        return json.load(r)


def fetch_mdn() -> int:
    """Streams the repo snapshot and keeps only the folders we want (nothing big on disk)."""
    out = os.path.join(RAW, "mdn")
    n = 0
    with get(MDN_TARBALL) as resp, tarfile.open(fileobj=resp, mode="r|gz") as tar:
        for m in tar:
            if not m.isfile() or not m.name.endswith(".md"):
                continue
            rel = m.name.split("/", 1)[1]                      # drop "content-main/"
            if not rel.startswith(MDN_KEEP):
                continue
            dest = os.path.join(out, *rel.split("/")[2:])      # drop "files/en-us/"
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with tar.extractfile(m) as src, open(dest, "wb") as f:
                shutil.copyfileobj(src, f)
            n += 1
            if n % 2000 == 0:
                print(f"  MDN: {n} pages…", flush=True)
    return n


def tree(repo: str, ref: str, path: str) -> list[str]:
    """Every file under `path` in a GitHub repo, in 1-3 API calls."""
    sha = ref
    for part in path.split("/"):
        entries = get_json(f"https://api.github.com/repos/{repo}/git/trees/{sha}")["tree"]
        sha = next(e["sha"] for e in entries if e["path"] == part)
    t = get_json(f"https://api.github.com/repos/{repo}/git/trees/{sha}?recursive=1")
    return [f"{path}/{e['path']}" for e in t["tree"] if e["type"] == "blob"]


def fetch_files(repo: str, ref: str, path: str, exts: tuple, name: str) -> int:
    files = [f for f in tree(repo, ref, path) if f.endswith(exts)]
    out = os.path.join(RAW, name)

    def one(f):
        dest = os.path.join(out, *f[len(path) + 1:].split("/"))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        url = f"https://raw.githubusercontent.com/{repo}/{ref}/" + urllib.request.quote(f)
        with get(url) as r, open(dest, "wb") as fh:
            fh.write(r.read())

    with ThreadPoolExecutor(8) as ex:
        list(ex.map(one, files))
    return len(files)


GODOT_VERSION = "4.8"          # matches the Godot the game uses; change to follow an upgrade
GODOT_KEEP = ("getting_started/", "tutorials/", "classes/")


def fetch_godot() -> int:
    """Godot docs (godotengine/godot-docs, CC-BY 3.0): tutorials and the class reference, as .rst."""
    out = os.path.join(RAW, "godot")
    url = f"https://codeload.github.com/godotengine/godot-docs/tar.gz/refs/heads/{GODOT_VERSION}"
    n = 0
    with get(url) as resp, tarfile.open(fileobj=resp, mode="r|gz") as tar:
        for m in tar:
            if not m.isfile() or not m.name.endswith(".rst"):
                continue
            rel = m.name.split("/", 1)[1]
            if not rel.startswith(GODOT_KEEP):
                continue
            dest = os.path.join(out, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with tar.extractfile(m) as src, open(dest, "wb") as f:
                shutil.copyfileobj(src, f)
            n += 1
    return n


SQLITE_ZIP = "https://sqlite.org/2026/sqlite-doc-3550000.zip"
# The pages about writing SQL (the rest of the zip is mostly SQLite's C interface and internals).
SQLITE_PAGES = re.compile(r"(lang(_\w+)?|windowfunctions|datatype3|foreignkeys|autoinc|json1|partialindex|expridx|"
                          r"stricttables|withoutrowid|gencol|returning|eqp|queryplanner|nulls|quirks|flextypegood)\.html")


class _Markdown(HTMLParser):
    """Just enough HTML -> Markdown for the SQLite pages: headings, code, lists; no menus or diagrams."""
    SKIP = {"head", "script", "style", "svg", "details", "button"}

    def __init__(self):
        super().__init__()
        self.out, self.skip, self.divs, self.pre = [], 0, [], False

    def handle_starttag(self, tag, attrs):
        if tag == "div":
            hidden = "nosearch" in (dict(attrs).get("class") or "")
            self.divs.append(hidden)
            self.skip += hidden
        elif tag in self.SKIP:
            self.skip += 1
        elif self.skip:
            return
        elif tag in ("h1", "h2", "h3", "h4"):
            self.out.append("\n\n## " if tag in ("h1", "h2") else "\n\n### ")
        elif tag == "pre":
            self.pre = True
            self.out.append("\n\n```sql\n")
        elif tag == "li":
            self.out.append("\n- ")
        elif tag in ("p", "tr", "table", "ul", "ol", "blockquote", "br"):
            self.out.append("\n\n" if tag != "tr" else "\n")

    def handle_endtag(self, tag):
        if tag == "div":
            if self.divs:
                self.skip -= self.divs.pop()
        elif tag in self.SKIP:
            self.skip -= 1
        elif tag == "pre" and not self.skip:
            self.pre = False
            self.out.append("\n```\n\n")
        elif tag in ("h1", "h2", "h3", "h4") and not self.skip:
            self.out.append("\n\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data if self.pre else re.sub(r"\s+", " ", data))


def fetch_sqlite() -> int:
    out = os.path.join(RAW, "sqlite")
    os.makedirs(out, exist_ok=True)
    with get(SQLITE_ZIP) as r:
        data = io.BytesIO(r.read())
    n = 0
    with zipfile.ZipFile(data) as z:
        for member in z.namelist():
            name = member.split("/", 1)[-1]
            if not SQLITE_PAGES.fullmatch(name):
                continue
            html = z.read(member).decode("utf-8", "replace")
            md = _Markdown()
            md.feed(html)
            title = re.search(r"<title>(.*?)</title>", html, re.S)
            title = " ".join(title.group(1).split()) if title else name[:-5]
            with open(os.path.join(out, name[:-5] + ".md"), "w", encoding="utf-8") as f:
                text = re.sub(r"(?m)^[a-z][a-z-]*:[ \t\xa0]*$", "", "".join(md.out))   # names left over from the diagrams
                text = re.sub(r"(?m)^[ \t\xa0]+$", "", text)
                f.write(f"---\ntitle: SQL {title}\n---\n" + re.sub(r"\n{3,}", "\n\n", text))
            n += 1
    return n


SOURCES = {
    "sqlite": fetch_sqlite,
    "typescript": lambda: fetch_files("microsoft/TypeScript-Website", "v2", "packages/documentation/copy/en", (".md",), "typescript"),
    "tailwind": lambda: fetch_files("tailwindlabs/tailwindcss.com", "main", "src/docs", (".mdx",), "tailwind"),
    "mdn": fetch_mdn,
    "godot": fetch_godot,
}


def main():
    """python fetch_docs.py            everything (replaces docs/raw)
       python fetch_docs.py godot      only Godot (keeps the rest)"""
    picked = [a.lower() for a in sys.argv[1:]] or list(SOURCES)
    unknown = [p for p in picked if p not in SOURCES]
    if unknown:
        sys.exit(f"Unknown source {unknown}: choose from {list(SOURCES)}")
    os.makedirs(RAW, exist_ok=True)
    t0 = time.time()
    for name in picked:
        shutil.rmtree(os.path.join(RAW, name), ignore_errors=True)
        print(f"{name}…", flush=True)
        print("  ", SOURCES[name](), "pages", flush=True)
    print(f"Done in {time.time() - t0:.0f} s. Now run: python docs\\build_index.py")


if __name__ == "__main__":
    sys.exit(main())
