"""Letting chosen devices on the home network use Cygwah (config.json -> "network").

A request from this PC itself always gets in. A request from another device must:
  1. come from a MAC address in "allowedMacs" (looked up in this PC's ARP table, which
     only knows devices on the same local network), and
  2. give the password (the browser asks once: any user name, the password from
     config.json). 10 wrong tries from one address lock it out for 5 minutes.
A MAC address can be faked by anyone on the same Wi-Fi, so the password is the real lock.
Network devices get the chat only: Actions (files and commands) are refused for them.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import subprocess
import time

LCLAI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(LCLAI, "config.json")
LOCAL = {"127.0.0.1", "::1", "localhost"}


def _load() -> dict:
    try:
        with open(CONFIG, encoding="utf-8") as f:
            return json.load(f).get("network", {}) or {}
    except (OSError, ValueError):
        return {}


CFG = _load()
ENABLED = bool(CFG.get("enabled")) and bool(CFG.get("password")) and bool(CFG.get("allowedMacs"))


def norm_mac(m: str) -> str:
    return ":".join(p.zfill(2) for p in re.split(r"[:-]", str(m).strip().lower()))


ALLOWED = {norm_mac(m) for m in CFG.get("allowedMacs", [])}


def own_addresses() -> set[str]:
    """This PC's own IPv4 addresses (it has no ARP entry for itself)."""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-NetIPAddress -AddressFamily IPv4).IPAddress"],
                             capture_output=True, text=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW).stdout
        return {a.strip() for a in out.split() if a.strip()}
    except Exception:
        return set()


OWN = own_addresses() | LOCAL


NET_PORT = int(os.environ.get("CYGWAH_NET_PORT", "5003"))   # https for the home network


def lan_urls(port: int, scheme: str = "http") -> list[str]:
    """Addresses to open on a phone: private home-network ranges only."""
    private = re.compile(r"^(192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.)")
    return [f"{scheme}://{a}:{port}/" for a in sorted(OWN) if private.match(a) and not a.startswith("172.31.")]


_mac_cache: dict[str, tuple[float, str | None]] = {}


def mac_of(ip: str) -> str | None:
    hit = _mac_cache.get(ip)
    if hit and time.time() - hit[0] < 60:
        return hit[1]
    mac = None
    try:
        out = subprocess.run(["arp", "-a", ip], capture_output=True, text=True, timeout=5,
                             creationflags=subprocess.CREATE_NO_WINDOW).stdout
        m = re.search(r"\b" + re.escape(ip) + r"\s+([0-9a-fA-F]{2}(?:[-:][0-9a-fA-F]{2}){5})", out)
        mac = norm_mac(m.group(1)) if m else None
    except Exception:
        pass
    _mac_cache[ip] = (time.time(), mac)
    return mac


_fails: dict[str, tuple[int, float]] = {}


def _password_ok(header: str) -> bool:
    if not header.lower().startswith("basic "):
        return False
    try:
        given = base64.b64decode(header[6:]).decode("utf-8", "replace")
    except Exception:
        return False
    given = given.split(":", 1)[1] if ":" in given else given
    sha = lambda s: hashlib.sha256(s.encode()).digest()   # noqa: E731  (same length: constant-time compare)
    return hmac.compare_digest(sha(given), sha(str(CFG.get("password", ""))))


def check(ip: str, auth_header: str) -> tuple[int, str] | None:
    """None if the request may go on, else (status, message)."""
    ip = ip.removeprefix("::ffff:")
    if ip in OWN:
        return None
    if not ENABLED:
        return 403, "Cygwah only works on the PC it runs on."
    mac = mac_of(ip)
    if not mac or mac not in ALLOWED:
        print(f"Blocked {ip}  MAC {mac or 'unknown'}", flush=True)
        return 403, (f"This device is not allowed to use Cygwah.\nIP: {ip}\nMAC: {mac or 'unknown'}\n"
                     "If it's yours, add this MAC to allowedMacs in config.json on the PC, then restart Cygwah.")
    count, since = _fails.get(ip, (0, 0.0))
    if count >= 10 and time.time() - since < 300:
        return 429, "Too many wrong passwords. Wait 5 minutes."
    if not _password_ok(auth_header or ""):
        if auth_header:
            _fails[ip] = (count + 1 if time.time() - since < 300 else 1, time.time())
            print(f"Wrong password from {ip}  MAC {mac}", flush=True)
        return 401, "Password required."
    _fails.pop(ip, None)
    return None


def is_remote(ip: str) -> bool:
    return ip.removeprefix("::ffff:") not in OWN
