"""Takes a screenshot of one of Cygwah's running apps (his dev servers on this PC).

Uses Microsoft Edge (or Chrome) in headless mode with a throwaway profile, so your own
browser, tabs and logins aren't touched. Only addresses on this PC are allowed
(localhost / 127.0.0.1): it's for looking at what he built, not at websites.
"""
import base64
import os
import re
import shutil
import subprocess
import tempfile
import time

BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Google\Chrome\Application\chrome.exe")]
LOCAL_URL = re.compile(r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d{2,5})?(/[^\s]*)?$")


class ShotError(ValueError):
    pass


def take(url: str, width: int = 1280, height: int = 800) -> dict:
    if not LOCAL_URL.match(url or ""):
        raise ShotError("Only apps running on this PC (http://localhost:…) can be screenshotted.")
    browser = next((b for b in BROWSERS if os.path.isfile(b)), None)
    if not browser:
        raise ShotError("Neither Edge nor Chrome was found.")
    tmp = tempfile.mkdtemp(prefix="cygwah_shot_")
    out = os.path.join(tmp, "shot.png")
    try:
        subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                        "--disable-extensions", f"--user-data-dir={os.path.join(tmp, 'profile')}",
                        f"--window-size={width},{height}", "--virtual-time-budget=4000", f"--screenshot={out}", url],
                       capture_output=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(20):
            if os.path.exists(out) and os.path.getsize(out) > 0:
                break
            time.sleep(0.25)
        if not os.path.exists(out):
            raise ShotError("The browser didn't produce a screenshot (is the app still running?).")
        with open(out, "rb") as f:
            data = base64.b64encode(f.read()).decode()
        return {"url": url, "dataUrl": "data:image/png;base64," + data, "width": width, "height": height}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
