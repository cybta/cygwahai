"""The weekly study timetable: schedule.json, checked every half minute by the server.

Inside a day's window it loads the coding model and starts study mode for the time
that's left. It only works while Cygwah is running and the computer is awake; started
or woken halfway through a window, it studies the rest of it. If you stop a scheduled
session, it stays stopped until the next day. The file is re-read every time, so
edits apply without a restart.
"""
import json
import os
import sys
import threading
import time

import notebook
import publish
import study

LCLAI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = os.environ.get("CYGWAH_SCHEDULE") or os.path.join(LCLAI, "schedule.json")     # override: tests only
PROFILES = os.path.join(LCLAI, "profiles", "mac") if sys.platform == "darwin" else os.path.join(LCLAI, "profiles")
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
AREAS = {"web": ["HTML", "CSS", "Tailwind", "JavaScript", "TypeScript"], "html": ["HTML"], "css": ["CSS"],
         "tailwind": ["Tailwind"], "javascript": ["JavaScript"], "js": ["JavaScript"], "typescript": ["TypeScript"],
         "ts": ["TypeScript"], "godot": ["Godot", "GDScript"], "gdscript": ["GDScript"], "sql": ["SQL"],
         "python": ["Python"], "c++": ["C++"], "cpp": ["C++"], "c#": ["C#"], "csharp": ["C#"], "arduino": ["Arduino"]}


def areas(names: list) -> list[str]:
    unknown = [n for n in names if str(n).strip().lower() not in AREAS]
    if unknown:
        raise ValueError(f"unknown subject(s) {unknown}; known: {', '.join(sorted(AREAS))}")
    return list(dict.fromkeys(a for n in names for a in AREAS[str(n).strip().lower()]))


def window(plan: dict, now: time.struct_time) -> tuple[float, list[str]] | None:
    """(minutes left, subjects) if `now` falls inside today's slot."""
    slot = plan.get("days", {}).get(DAYS[now.tm_wday])
    if not plan.get("enabled") or not slot:
        return None
    mins = lambda s: int(s.split(":")[0]) * 60 + int(s.split(":")[1])  # noqa: E731
    start, end, at = mins(slot["from"]), mins(slot["to"]), now.tm_hour * 60 + now.tm_min
    return (end - at, areas(slot["study"])) if start <= at < end else None


class Scheduler:
    def __init__(self):
        self.ours = None          # id of the session this timetable started
        self.slot = None          # its (subjects, from, to), for the branch name
        self.skip = None          # the date you stopped it on
        self.retry_at = 0.0
        self.said = None
        self.state_file = os.path.join(notebook.NB, "schedule_state.json")
        self.skip = notebook._read_json(self.state_file, {}).get("skip")

    def say(self, text: str):
        if text != self.said:                       # not the same line every half minute
            self.said = text
            print("[schedule]", text, flush=True)

    def tick(self):
        now = time.localtime()
        today = time.strftime("%Y-%m-%d", now)
        try:
            with open(FILE, encoding="utf-8") as f:
                plan = json.load(f)
            slot = window(plan, now)
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
            return self.say(f"schedule.json has a problem: {e}")
        state = study.STUDY.state
        mine = self.ours is not None and state.get("id") == self.ours
        if state.get("running"):
            if mine and not slot:                   # switched off in the file while running
                study.STUDY.stop()
            return
        if mine:                                    # our session has ended
            self.ours = None
            if plan.get("publish") is True and self.slot:
                self.publish(dict(state))
            if study.STUDY.stop_flag.is_set() and slot:
                self.skip = today
                notebook.ensure()
                notebook._write_json(self.state_file, {"skip": today})
            elif state.get("error"):
                self.retry_at = time.time() + 300
        if not slot or self.skip == today or slot[0] < 5 or time.time() < self.retry_at:
            return
        if not self.load_model(plan.get("model", "coder.kcpps")):
            self.retry_at = time.time() + 120
            return
        left = window(plan, time.localtime())       # loading took a while
        if left and left[0] >= 5:
            self.say(f"studying {', '.join(left[1])} for {left[0]} min")
            day = plan["days"][DAYS[time.localtime().tm_wday]]
            self.slot = (day["study"], day["from"], day["to"])
            self.ours = study.STUDY.start(left[0], left[1]).get("id")

    def publish(self, state: dict):
        try:
            url = publish.publish(state, *self.slot)
            self.say(f"study notes published: {url}" if url else "nothing to publish")
        except Exception as e:                      # offline, not signed in…: the notes stay in notebook/
            self.say(f"couldn't publish the study notes: {e}")

    def load_model(self, profile: str) -> bool:
        try:
            with open(os.path.join(PROFILES, os.path.basename(profile)), encoding="utf-8") as f:
                wanted = os.path.splitext(os.path.basename(json.load(f)["model_param"].replace("\\", "/")))[0]
            loaded = lambda: wanted in study._get("/api/v1/model").get("result", "")  # noqa: E731
            if loaded():
                return True
            self.say(f"switching to {wanted}")
            if not study._post("/api/admin/reload_config", {"filename": os.path.basename(profile)}, 30).get("success"):
                self.say("couldn't switch models: start Cygwah with start-mac.sh or start.bat")
                return False
            time.sleep(5)
            for _ in range(100):
                try:
                    if loaded():
                        return True
                except OSError:
                    pass                            # KoboldCpp is restarting
                time.sleep(3)
            self.say(f"{wanted} didn't load")
        except (OSError, ValueError, KeyError) as e:
            self.say(f"can't load the coding model ({type(e).__name__}: {e})")
        return False

    def run(self):
        while True:
            try:
                self.tick()
            except Exception as e:                  # never let the timetable thread die
                self.say(f"error: {type(e).__name__}: {e}")
            time.sleep(30)


def start():
    threading.Thread(target=Scheduler().run, daemon=True).start()
