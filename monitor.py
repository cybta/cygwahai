#!/usr/bin/env python3
"""Live CPU, GPU and RAM use on a Mac, next to what Cygwah's own processes take.

    python3 monitor.py          in this window, every few seconds; Ctrl+C to stop
    python3 monitor.py --web    feeds http://127.0.0.1:5002/monitor.html (start-mac.sh runs it)

Only reads system statistics (no sudo), so it can run or stop at any time without
touching Cygwah.
"""
import json
import os
import re
import subprocess
import sys
import time


WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "monitor.json")


def run(*cmd: str) -> str:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout


def cpu() -> float:
    # The first sample of `top` covers the time since boot, so take the second.
    idle = re.findall(r"CPU usage:.*?([\d.]+)% idle", run("top", "-l", "2", "-n", "0", "-s", "1"))
    return 100 - float(idle[-1])


def gpu() -> tuple[float | None, float]:
    """(busy %, GB of memory in use)."""
    out = run("ioreg", "-r", "-d", "1", "-c", "IOAccelerator")
    busy = re.search(r'"Device Utilization %"=(\d+)', out)
    mem = re.search(r'"In use system memory"=(\d+)', out)
    return (float(busy.group(1)) if busy else None), (int(mem.group(1)) / 1e9 * 0.9313 if mem else 0.0)


def ram(total: int) -> tuple[float, float]:
    """(GB used, GB of swap). Used = app + wired + compressed, as in Activity Monitor."""
    out = run("vm_stat")
    page = int(re.search(r"page size of (\d+)", out).group(1))
    n = {k: int(v) for k, v in re.findall(r"^(.+?):\s+(\d+)\.", out, re.M)}
    used = (n["Anonymous pages"] - n["Pages purgeable"] + n["Pages wired down"] + n["Pages occupied by compressor"]) * page
    swap = re.search(r"used = ([\d.]+)M", run("sysctl", "-n", "vm.swapusage"))
    return used / 2**30, float(swap.group(1)) / 1024 if swap else 0.0


def cygwah() -> list[dict]:
    """Cygwah's processes. CPU is per core, so it can pass 100%."""
    names = {"koboldcpp": "model (KoboldCpp)", "bridge/server.py": "chat server", "bridge/sqlrun.py": "running SQL"}
    found = {}
    for line in run("ps", "-axo", "%cpu=,rss=,command=").splitlines():
        c, rss, command = line.split(None, 2)
        for key, label in names.items():
            if key in command and not command.startswith(("/bin/zsh", "/bin/sh", "caffeinate")):
                a, b = found.get(label, (0.0, 0))
                found[label] = (a + float(c), b + int(rss))
    return [{"name": label, "cpu": c, "ram": rss / 2**20} for label, (c, rss) in found.items()]


def bar(percent: float) -> str:
    filled = round(min(max(percent, 0), 100) / 4)
    return "█" * filled + "░" * (25 - filled)


def main():
    if sys.platform != "darwin":
        sys.exit("This monitor is for macOS. On Windows use Task Manager.")
    total = int(run("sysctl", "-n", "hw.memsize"))
    gb = total / 2**30
    while True:
        c, (g, gmem), (used, swap), procs = cpu(), gpu(), ram(total), cygwah()
        if "--web" in sys.argv:            # a file the chat server already serves: no restart needed
            data = {"time": time.time(), "cpu": c, "gpu": g, "gpuMemory": gmem, "ramUsed": used, "ramTotal": gb,
                    "swap": swap, "processes": procs}
            with open(WEB + ".tmp", "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(WEB + ".tmp", WEB)
            time.sleep(1)
            continue
        procs = [f"  {p['name']:<18} CPU {p['cpu']:5.0f}%   RAM {p['ram']:5.1f} GB" for p in procs]
        lines = [f"Cygwah monitor   {time.strftime('%H:%M:%S')}   (Ctrl+C to stop)", "",
                 f"CPU  {bar(c)} {c:4.0f}%",
                 f"GPU  {bar(g)} {g:4.0f}%   {gmem:.1f} GB in use" if g is not None else "GPU  not available",
                 f"RAM  {bar(used / gb * 100)} {used / gb * 100:4.0f}%   {used:.1f} of {gb:.0f} GB, swap {swap:.1f} GB",
                 ""] + (procs or ["  Cygwah isn't running."])
        if sys.stdout.isatty():
            os.system("clear")
        print("\n".join(lines), flush=True)
        if "--once" in sys.argv:
            return
        time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
