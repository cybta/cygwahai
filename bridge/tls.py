"""HTTPS for devices on the home network, so browsers allow the microphone there too.

The certificate is made on this PC by OpenSSL (the copy that comes with Git) and signed
by itself, so a phone warns about it once: accept it ("Advanced → Proceed" / "Show
details → visit"). It names this PC's network addresses, and is remade when they change
or after ~2 years. Kept in certs/ (not in git).
"""
import os
import shutil
import subprocess

LCLAI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(LCLAI, "certs")
CERT, KEY, NAMES = (os.path.join(DIR, n) for n in ("cygwah.crt", "cygwah.key", "names.txt"))
OPENSSL = shutil.which("openssl") or next((p for p in (r"C:\Program Files\Git\usr\bin\openssl.exe",
                                                     r"C:\Program Files\Git\mingw64\bin\openssl.exe") if os.path.isfile(p)), None)


def ensure(ips: list[str]) -> tuple[str, str] | None:
    """(cert, key) paths, made if missing or if the PC's addresses changed. None without OpenSSL."""
    names = ",".join(sorted(set(ips) | {"127.0.0.1"})) + ",DNS:localhost"
    if os.path.exists(CERT) and os.path.exists(KEY):
        try:
            if open(NAMES, encoding="utf-8").read().strip() == names:
                return CERT, KEY
        except OSError:
            pass
    if not OPENSSL:
        return None
    os.makedirs(DIR, exist_ok=True)
    san = ",".join(f"IP:{ip}" for ip in sorted(set(ips) | {"127.0.0.1"})) + ",DNS:localhost"
    # Our own tiny OpenSSL config: the system's OPENSSL_CONF may point to a file that doesn't
    # exist (on this PC: a PostgreSQL leftover), and OpenSSL then refuses to start.
    cnf = os.path.join(DIR, "openssl.cnf")
    with open(cnf, "w", encoding="utf-8") as f:
        f.write("[req]\ndistinguished_name = dn\nprompt = no\n[dn]\nCN = Cygwah on this PC\n")
    env = dict(os.environ, OPENSSL_CONF=cnf)
    r = subprocess.run([OPENSSL, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256", "-days", "800",
                        "-config", cnf, "-subj", "/CN=Cygwah on this PC", "-addext", f"subjectAltName={san}",
                        "-keyout", KEY, "-out", CERT], capture_output=True, text=True, timeout=60, env=env,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    if r.returncode or not os.path.exists(CERT):
        print("Couldn't make the HTTPS certificate:", (r.stderr or r.stdout).strip()[:300], flush=True)
        return None
    with open(NAMES, "w", encoding="utf-8") as f:
        f.write(names)
    return CERT, KEY
