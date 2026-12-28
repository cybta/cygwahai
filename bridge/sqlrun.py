"""Runs the SQL script on stdin against an empty SQLite database in memory.

Started by sandbox.py in its own process, so it can be stopped if a query never ends.
ATTACH is refused (it's how SQL reaches files; VACUUM INTO uses it too), and Python
doesn't load SQLite extensions unless asked, so a script can't touch the PC.
Prints the rows of each query, or "SQLError: ..." and exits with 1.
"""
import sqlite3
import sys

MAX_ROWS = 50


def authorize(action, *_):
    return sqlite3.SQLITE_DENY if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH) else sqlite3.SQLITE_OK


def statements(script: str):
    part = ""
    for piece in script.split(";"):
        part += piece + ";"
        if sqlite3.complete_statement(part):     # not inside a string, comment or trigger body
            yield part
            part = ""
    if part.strip(" ;\n\t"):
        yield part


def main() -> int:
    script = sys.stdin.buffer.read().decode("utf-8", "replace").rstrip().rstrip(";")
    db = sqlite3.connect(":memory:", isolation_level=None)
    db.execute("PRAGMA hard_heap_limit = 200000000")
    db.execute("PRAGMA foreign_keys = ON")
    db.set_authorizer(authorize)
    for sql in statements(script):
        try:
            cur = db.execute(sql)
            if cur.description:
                print(" | ".join(c[0] for c in cur.description))
                for n, row in enumerate(cur):
                    if n == MAX_ROWS:
                        print("… (more rows)")
                        break
                    print(" | ".join("NULL" if v is None else str(v) for v in row))
        except (sqlite3.Error, sqlite3.Warning, MemoryError) as e:
            print(f"SQLError: {e} (in: {' '.join(sql.split())[:160]})")
            return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
