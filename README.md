# Cygwah

A private AI assistant that runs entirely on this PC: no internet, no account,
no filters. You can chat with it in a modern web page, talk to it with the
microphone, give it documents, images and recordings, and it looks things up in
offline web-development docs before answering coding questions.

His name is **Cygwah**. Call him "Don Cygwah" and he plays along as a mafia don.

## Quick start

1. First time only (online): `.\setup.ps1` (add `-Coder` for the coding model).
2. Double-click **`start.bat`** (everyday) or **`start-coder.bat`** (coding).
3. The chat opens at **http://127.0.0.1:5002**. The status dot turns green once
   the model has loaded (10 to 60 seconds).

Close the KoboldCpp window to stop the AI. The minimized **Cygwah ears** window
(speech, files and docs) can be left open; the next start replaces it.

On a Mac, see [On a Mac](#on-a-mac) below.

## On a Mac

For Apple silicon Macs (set up and tried on an M4 with 16 GB). Needs Python 3 and
Node 22+; FFmpeg is optional (audio and video files).

1. First time only (online): `./setup-mac.sh`. It downloads **both models**, KoboldCpp,
   Whisper, the Python packages and the docs, SQLite's included (~10 GB). Safe to run again.
2. `./start-mac.sh`, and leave the Terminal window open. The chat opens at
   **http://127.0.0.1:5002**. Ctrl+C stops it.

| | Everyday (starts first) | Coder |
|---|---|---|
| Model | Qwen3-VL-4B Instruct, abliterated (2.4 GB) | Qwen3.5-9B Q4_K_M (5.7 GB) |
| Sees images | Yes | No (its image reader isn't installed) |
| Unfiltered | Yes | No (stock model) |
| Context | 8,192 tokens | 8,192 tokens |

Click the model name at the top of the page to switch. The settings are in
`profiles/mac/`; thinking is turned off for the 9B so it answers straight away.

What differs from Windows:

- **Works:** chat, memory, story characters, files, voice, the docs library and your
  notebook lessons.
- **Actions:** works, with zsh. See below.
- **Doesn't work:** dialogue for voice-tools projects and screenshots need the Windows setup.
- **Not tried yet:** study mode, phone access.
- Without voice-tools there is no network lock. The server still listens on this
  Mac only.
- **Lessons you write yourself:** save `notebook/lessons/my-skill.md` with a `# Title`,
  a `- Status: ✅` line and a `## Lesson` heading, then restart. It's used in Coder and
  Web Dev when your question shares words with the title.
- **In an editor:** point Continue (or any OpenAI-compatible tool) at
  `http://127.0.0.1:5001/v1`. It talks to the model only, without memory or docs.

## Chats, memory and names

- **Chats are saved on the PC** in `chats\` (one file each), so the PC and your phone
  see the same chats and clearing the browser loses nothing. A deleted chat moves to
  `chats\deleted\`. The browser keeps a copy and syncs every 20 seconds.
- **Memory:** lasting facts about you go in `memory.md` (one per line). He adds one by
  ending a reply with a ```` ```remember ```` block; it's saved right away and shown
  under the reply with **Forget**. Edit the list in ⚙ Settings → Memory.
- He calls you **Don Charo** (`USER_NAME` in `ui/app.js`), and he's Cygwah (`AI_NAME`).
- **Incognito chats:** start a message with **`/incognito`** (e.g. `/incognito how do I…`; the older `/ignore-conv` works too).
  That chat (🕶 in the sidebar) is never saved (not in the browser, not in `chats\`, not
  synced), and nothing from it is remembered: no memory facts, no notebook mistakes, and
  git commits from it get a generic message. It's gone when you refresh or close the page.
  He still uses what he already knew. KoboldCpp keeps the last conversation in its
  memory (RAM) until the next one replaces it, but never writes it to disk.
- Mistakes the self-check catches in normal chats are added to `notebook\mistakes.md`
  too, and his recent mistakes are shown to him in Coder and Web Dev.
- `chats\` and `memory.md` are in `.gitignore`.

## Story characters

Write a character once and reuse them in any story: one short Markdown file each in
`characters\` (`mira-vasquez.md`), with a `# Full Name` heading and lines for looks,
personality, hobbies, speech, history and relationships. Edit them in Notepad or in
⚙ Settings → Characters. `characters\README.md` has the format; Mira and Tom are samples.

- `/story mira tom: they find a stowaway` starts a **Storyteller** chat with those two
  loaded. A name is the file name or any word of the heading. Commas and "and" are fine.
- `/story mira tom` loads them and waits for your first direction.
- `/story a heist in 1920s Chicago` (no known names) is a fresh story with no saved characters.

A 🎭 banner at the top of the chat shows the cast, how much of his memory they use, and
any name with no file. The sheets are copied into the chat when it starts, so they stay
in every reply, and editing a file changes new stories, not ones already going.
Nothing from a story chat goes into `memory.md`. Keep sheets to ~10 lines (100 to 200
tokens): the everyday model only remembers ~3,000 words of the whole chat, so two or three
characters fit well and ten would crowd out the story. Your characters are in `.gitignore`.

## The two models

Only one runs at a time: the GPU (GTX 970, 4 GB) and RAM fit one.

| | Everyday: `start.bat` | Coding: `start-coder.bat` |
|---|---|---|
| Model | Qwen3-VL-4B Instruct, abliterated | Qwen3-Coder-30B-A3B Instruct |
| Sees images | Yes | No |
| Unfiltered | Yes (abliterated: refusals removed) | No (stock model) |
| Code quality | OK for snippets | Much better: typed, correct, follows docs |
| Speed | ~13 tokens/s | ~10 tokens/s, ~35 s extra when it reads docs |
| Memory | ~3.7 GB of video memory | ~2.3 GB video memory + **~16 GB RAM** |
| Context ("memory" of the chat) | 4,096 tokens (~3,000 words) | 8,192 tokens |

**Switch models in the page:** click the model name at the top and pick the other one
(about 25 to 60 seconds; the dot turns green when it's ready). `start.bat` starts the
everyday model, `start-coder.bat` the coding one. Running either again replaces the
running Cygwah, so there's no need to close windows first.

The model options live in **`profiles\everyday.kcpps`** and **`profiles\coder.kcpps`**
(KoboldCpp settings files, made with `koboldcpp.exe <options> --exportconfig <file>`).
Both make KoboldCpp listen on this PC only (`--host 127.0.0.1`); before that it was
reachable from the whole network. Close big programs before switching to the coding
model: it leaves ~5 GB of RAM free.

## What it can do

- **Chat** with streaming replies, code blocks with Copy, tables, saved chats
  (stored in the browser), Regenerate, and Stop. Hover a chat in the sidebar to
  **rename** it (✏, or double-click the title) or **export** it (⬇) as Markdown
  (readable) or JSON (complete, with images and files). Exports go to Downloads.
  Clearing the browser's site data deletes chats, so export the ones you want to keep.
- **Personalities** (⚙ Settings, or the pill at the top right):
  **Concise** (default, short answers), **Coder** (JS/TS/Python/Godot 4),
  **Web Dev** (HTML, CSS, Tailwind v4, JS, TS), **Storyteller**, **Custom**.
  Each sets its own reply length and creativity, and both are adjustable.
- **Voice input**: click 🎤 or press **Ctrl+M**, speak, pause. Whisper turns it
  into text (about 2 s, on the CPU) and it's sent. Auto-send can be turned off in
  Settings. Cygwah answers in text only.
- **Attachments**: 📎, drag and drop, or paste an image.
  - Documents: PDF, DOCX, PPTX, and any text or code file (`.js`, `.ts`, `.gd`,
    `.py`, `.md`, `.csv`, `.json`, …)
  - Images: needs the everyday model. Small images are enlarged to 1024 px,
    which made text in them readable in testing.
  - Audio and video (MP3, WAV, M4A, OGG, FLAC, MP4, MKV, …): transcribed
    offline, up to 15 minutes.
  - Everything must fit the chat's memory, so long files are cut. The file then
    shows in yellow ("first 40% fits"). Click a file to see exactly what was sent.
- **Docs library**: in Web Dev and Coder, each question is first searched in
  offline copies of MDN, the TypeScript handbook and the Tailwind v4 docs. The
  best sections go to the model, and the reply lists them under 📚. Without
  them, both models wrote outdated Tailwind v3 code in testing; with them, v4.
  It can be turned off in Settings.

## Actions: Cygwah builds apps in his workspace

Ask him for something like "Create a Vite TypeScript app called counter-app that
counts 1, 2, 3", and he does it himself, step by step, inside
**`C:\cybta\cygwahai-tests`** (his workspace):

- **Commands** (`npm create vite …`, `npm install`, `npm run dev`) appear as a card
  with the command, warnings (🌐 downloads, ⚠ deletes, ⚠ paths outside the
  workspace) and **Run / Deny**. You can edit the command before running it.
  Output streams into the card. A dev server keeps running in the background with
  **Open** and **Stop** buttons.
- **File changes** show a before/after view (removed lines in red, added in green)
  with **Apply / Reject**. Every changed or deleted file is copied to
  `.cygwah-backup\<date-time>\` in the workspace first.
- **Reading, listing and `cd`** run without asking. `cd` works like a terminal: each
  chat keeps a current folder, and later commands and file paths use it.
- **Permission once per project:** a card offers **"Always allow file changes in
  my-app/"** and **"Always allow commands in my-app/"**. After that he works in that
  folder without asking (backups still happen). Commands that delete things, change
  system settings or mention paths outside the workspace still ask every time.
  Trusted folders are listed in ⚙ Settings → Actions, each with **Revoke**.
- **Several steps in one reply** run in order. "Approve this and the N after it"
  approves the rest of that reply at once. A failed or denied step skips the rest.
- After each step the result goes back to him and he continues, up to 25 steps in a row.
  Deny stops him; a new message from you skips anything still waiting.
- Turn it off in ⚙ Settings → Actions.

The workspace lock is enforced by the bridge (`bridge/actions.py`), not just the
page: every path is resolved and refused if it leaves the folder, and each action
needs a key that changes on every start. A **command** starts in the workspace,
but once it runs it can do anything your account can (an npm package's install
script, for one), which is why every command waits for your click. Read them.
Common bash habits are translated for Windows PowerShell 5.1: `a && b` and
`mkdir -p` (the output shows the translated command).

**Use the coding model (`start-coder.bat`) for this.** In testing, the everyday 4B
model scaffolded, installed and started the app, but then claimed it couldn't edit
files and tried to write them with `echo`. Its 4,096-token memory also fills up fast.
Dev servers he starts stop when the ears window closes normally; if you kill it,
check for a leftover `node` process.

## Code that checks itself (Phase 3)

- JavaScript/TypeScript code blocks in replies have **▶ Run**; HTML blocks have
  **👁 Preview** (a sealed frame: its scripts run, but it can't reach the page or the PC).
- In **Coder** and **Web Dev**, he runs his own code after each reply. If it fails, he
  gets the error and fixes it, up to 2 rounds per message. Code that needs a browser
  (`document`, React) or npm packages is skipped. Turn off in ⚙ Settings → Code checking.
- Code runs in a sandbox (`bridge/sandbox.py`): Node 22's permission mode locks it
  into a temporary folder, so it can't read or change your files or start programs
  (tested), with a 10-second limit. It can still use the network.

## Study mode (Phase 4)

Type **"study web for 3 hours"** (or "learn TypeScript for 45 minutes", "study css
for 1 hour"). A card shows the topic, time left, results and **Stop studying**; he
stops by himself when the time is up and writes a report. It runs in the ears server,
so it keeps going with the page closed (reopen the chat to see the card).

Each lesson: pick the topic he knows least → read the docs → write the lesson and an
exercise with a self-testing solution → run it in the sandbox → fix it (up to 3 tries) →
save it. Only lessons whose checks pass count as **verified**. HTML, CSS and Tailwind
lessons are saved as notes ("not tested"): running code can't check how a page looks.

Everything goes to **`notebook\`** (in `.gitignore`; remove that line to keep it in git):
`syllabus.json` (what to study: edit it), `lessons\*.md` (one readable file per
lesson), `mistakes.md` (the reason for each failure, shown to him in later sessions),
`progress.json`, `reports\*.md`. In Web Dev and Coder, a verified lesson that matches
your question is given to him first, before the docs (📚 Notebook: …). To make him
forget a lesson, delete its file and `notebook\notebook.db`.

In testing: 10 minutes of TypeScript on the coding model gave 7 lessons, all 7
verified (2 after fixing their own failing checks). Use the coding model for studying;
the PC is busy (GPU and CPU) the whole time. He still doesn't change his model:
the notebook is what makes him better next time.

**SQL:** "study sql for 1 hour" (or "study web and sql for 3 hours"). The SQLite docs
(public domain) are in the library. Lessons are verified by running them on an empty
in-memory database (`bridge/sqlrun.py`), which can't open or write files; ▶ Run works on
SQL code blocks too. It's SQLite's dialect, so other databases differ in places. With
several subjects he takes turns between them, and the time is shared.

**Sleep:** on a Mac the server stops it dozing off while he studies (`caffeinate`). Closing
the lid still puts it to sleep, and the study timer keeps counting.

**Python, C++, C#, Arduino:** "study python for 1 hour", "study c# and c++ for 2 hours". Their
docs are in the library. On a Mac, Python and C++ lessons are run and checked, locked in by
`sandbox-exec` (`bridge/macrun.py`): no network, nothing readable under `/Users`, nothing writable
outside a temporary folder. On Windows they're untested notes. C# and Arduino are always notes:
nothing here can run them.

## Weekly timetable

`schedule.json` says what he studies on which day, with which model. While Cygwah is running,
he switches to that model and studies until the slot ends (it takes over the model, so chat and
editor requests wait). Edit the file at any time; `"enabled": false` turns it off and ends a
scheduled session. Subjects: web, html, css, tailwind, javascript, typescript, sql, python,
c++, c#, arduino, godot, gdscript.

- Cygwah must be running and the computer awake at that time. It doesn't start itself or wake
  the computer. Started partway through a slot, he studies the rest of it.
- To stop a scheduled session, set `"enabled": false`: it ends within a minute.
- `"lesson_rules"` in the same file says how every lesson should be written (short, one topic,
  most important point first). They apply to sessions started from the chat too.
- The book icon at the top of the page shows what he's studying now, with links to the lessons.
- Reports are in `notebook/reports/`; the Terminal window shows progress.
- **Publishing:** with `"publish": true`, each scheduled session is pushed to a branch such as
  `study/web-sql-122826-1pm-4pm` with a pull request, its lessons under `study-notes/`
  (`bridge/publish.py`). Needs the GitHub CLI (`gh`), signed in. **If the repository is
  public, so are the notes.** Sessions you start from the chat aren't published.

## Monitor (Mac)

The pulse icon at the top of the page opens CPU, GPU and RAM use. `start-mac.sh` feeds it
(`monitor.py --web`); `python3 monitor.py` shows the same in a Terminal window.

## Actions on a Mac, and the workspace

`config.json` sets his workspace: `"actions": {"workspace": "~/cygwahai-tests", "allowFileChanges": false}`
(restart after changing it). With `allowFileChanges` he writes and deletes files there without
asking; every changed or deleted file is still copied to `.cygwah-backup/` first, and `.git`
folders are off limits. Commands (zsh on a Mac) still ask: once running, a command isn't held
inside the workspace.

## Godot

- **Docs:** the Godot 4.8 docs (tutorials + class reference, 11,700 sections) are in
  the library. Questions that mention Godot, GDScript, `@export`, CharacterBody2D… are
  answered from them first. Refresh with `docs\fetch_docs.py godot` then `build_index.py`
  (change `GODOT_VERSION` in `fetch_docs.py` when the game moves to a new Godot).
- **Study:** "study godot for 2 hours" (or "learn gdscript for 30 minutes").
  **GDScript** lessons (the language) are verified by running them in Godot 4.8
  headless; **Godot** lessons (nodes, physics, UI…) are notes, since they need a running
  game. A solution must use the feature it's about: an enum lesson without an `enum`
  doesn't count (he once "fixed" one that way).
- **▶ Run** works on GDScript code blocks that stand alone (`extends SceneTree`, work in
  `_init()`, `quit()`), and those are self-checked in Coder and Web Dev.
- **Safety:** Godot has no sandbox like Node's. Before running, scripts that use files,
  programs, the network, `load()`, `call()` and similar are refused, and each run uses a
  throwaway project folder. That blocks the obvious ways out, but it's a filter, not a
  locked box. Godot is found at `%LOCALAPPDATA%\Programs\Godot\Godot_v4.8-stable_win64_console.exe`
  (or set `CYGWAH_GODOT`).
- In testing, 8 minutes of GDScript gave 6 lessons: 5 verified, 1 not.
- Asking him to study a subject he has no docs for ("study rust…") gets a reply
  listing what he can study, instead of silently studying something else.

## Using Cygwah from a phone or another PC at home

Set in **`config.json`** (not in git: it holds the password; `config.example.json`
shows the format):

```json
{ "network": { "enabled": true,
               "allowedMacs": ["b6:1b:45:6f:35:b8", "1a:dc:8f:02:29:83"],
               "password": "…" } }
```

Then open **https://192.168.50.16:5003** on the device (the ears window prints the
address). It's https so the microphone works there too: the certificate is made on
this PC (`certs\`, by Git's OpenSSL) and signed by itself, so the browser warns once;
accept it. Then it asks for a password once: any user name, the password from
`config.json`. On the PC itself, http://127.0.0.1:5002 stays as it was.

- Only devices whose MAC address is in `allowedMacs` get in (looked up in this PC's
  ARP table, so only devices on the same home network). Others see "not allowed"
  with their MAC, and the attempt is logged in the ears window.
- Then the password. A MAC address is easy to fake on the same Wi-Fi, so the
  password is the real lock. 10 wrong tries lock that device out for 5 minutes.
- **Network devices get the chat only:** no Actions (files and commands). Typing,
  files, images and (over https) the microphone work.
- KoboldCpp stays private to the PC: the ears server passes the chat on to it.
- Each device keeps its own chat list.
- Both MACs above are "private" Wi-Fi addresses. Keep that setting fixed for the
  home network on the phone, or the device gets blocked when the address changes.
- Windows Firewall must allow port 5003 on the Private network, once (as admin):
  `New-NetFirewallRule -DisplayName "Cygwah (home network)" -Direction Inbound -Protocol TCP -LocalPort 5003 -Profile Private -RemoteAddress LocalSubnet -Action Allow`
- Turn it off with `"enabled": false`, then restart.

## More tools

- **Git in his projects:** after each round of file changes he makes a local commit in
  that project folder (author "Cygwah", never your name; a `.gitignore` is added for new
  repos). The card shows **📦 Saved as commit abc123 … Undo**. Undo makes a "revert"
  commit, so nothing is lost. Nothing in his workspace is ever pushed; a `git push` command always asks.
- **Dialogue for your voice-tools projects:** ask for lines ("write 4 lines where Tony
  apologizes to Grandpa") and he answers with a 🎙 card listing them. **Apply** adds them
  to `C:\cybta\voice-tools\projects\<project>.json` (characters must exist; numbering
  continues; new events are created; the project file is backed up to
  `backups\voice-tools\` first). **🔊 Generate voices** then runs voice-tools for the new
  lines. Every change asks you: it's outside his workspace.
- **📸 Look at it:** a running dev server's card can take a screenshot of the app
  (headless Edge with an empty profile, localhost only). With the 👁 Everyday model,
  **Ask Cygwah to check it** sends it to him to spot and fix layout problems.
- **Night school:** `night-school.bat [hours] [subjects]` (e.g. `night-school.bat 3 web`,
  `night-school.bat 2 godot`) starts Cygwah with the coding model, studies, writes the
  report and closes what it started. Log: `logs\night-school.log`. To run it every
  night, add it to Windows Task Scheduler (Cygwah can do it if you ask).

## How it fits together

```
 browser: http://127.0.0.1:5002  (ui/)
   │  chat (streaming)                     │  speech, files, docs search
   ▼                                       ▼
 KoboldCpp :5001                         bridge/server.py :5002  "Cygwah ears"
 (koboldcpp.exe + a model in models/)    runs with voice-tools' Python
                                         ├─ Whisper-small (from voice-tools/models)
                                         ├─ bridge/files.py    PDF/DOCX/PPTX, FFmpeg audio
                                         └─ bridge/library.py  docs/library.db search
```

Both servers listen only on this computer (127.0.0.1). The bridge imports
voice-tools' privacy lock, so it can't open any connection off the PC, and its
upload endpoints only accept requests from the Cygwah page itself. Nothing in
`C:\cybta\voice-tools` is changed; this project only borrows its Python
environment and its Whisper weights.

## Files

| Path | What it is |
|---|---|
| `start.bat` | Starts the bridge, opens the page, starts KoboldCpp. Model settings live here. |
| `start-coder.bat` | `start.bat coder` |
| `setup.ps1` | Downloads everything git doesn't keep (below). Safe to re-run. |
| `ui/index.html`, `ui/styles.css` | The page |
| `ui/app.js` | Chat, personalities, Cygwah's identity, saving, settings |
| `ui/markdown.js` | Safe Markdown rendering of replies |
| `ui/chattools.js` | Renaming and exporting chats |
| `ui/actions.js` | Actions: approval cards, diffs, live command output, the step loop |
| `bridge/actions.py` | Workspace-locked files and commands, backups, the action key |
| `bridge/network.py` | Home-network access: allowed MACs, password, lockout |
| `bridge/sandbox.py` | Runs JS/TS snippets locked into a temporary folder |
| `bridge/sqlrun.py` | Runs SQL on an empty in-memory database |
| `bridge/macrun.py` | Runs Python and C++ in a macOS sandbox |
| `bridge/schedule.py` / `schedule.json` | The weekly study timetable |
| `bridge/study.py` | Study mode: the lesson loop, time limit, report |
| `bridge/notebook.py` | The notebook: lessons, mistakes, progress, its search index |
| `ui/runner.js` | ▶ Run / 👁 Preview, and the self-check after replies |
| `ui/study.js` | Starting study mode from a message, the progress card |
| `ui/memory.js` | Memory: ```remember blocks, the Settings editor, mistakes in prompts |
| `ui/characters.js` | Story characters: `/story`, the cast in prompts, the Settings editor |
| `ui/sync.js` | Keeps the browser's chats in step with `chats\` on the PC |
| `ui/models.js` | The model switch behind the model name at the top |
| `bridge/store.py` | Chats and memory on the PC |
| `bridge/characters.py` | Story characters in `characters\` |
| `bridge/tls.py` | The HTTPS certificate for the home network |
| `bridge/voicetools.py` | Adding dialogue to voice-tools projects |
| `bridge/screenshot.py` | Screenshots of his running apps |
| `bridge/nightschool.py` / `night-school.bat` | Night school |
| `ui/voicelines.js` | The 🎙 dialogue cards |
| `profiles/*.kcpps` | KoboldCpp settings for each model (admin mode switches between them) |
| `config.json` | Your settings (network access). Not in git; see `config.example.json` |
| `ui/attach.js` | Attachments: reading, shrinking images, fitting them in memory |
| `ui/voice.js` | Microphone recording and silence detection |
| `ui/library.js` | Docs lookup before Web Dev / Coder replies, and the 📚 sources |
| `bridge/server.py` | The local server: page, speech-to-text, file and docs endpoints |
| `bridge/files.py` | Documents to text, audio to samples |
| `bridge/library.py` | Docs search and ranking |
| `docs/fetch_docs.py` | Downloads the docs into `docs/raw/` |
| `docs/build_index.py` | Builds the search index `docs/library.db` |

**Not in git** (see `.gitignore`; `setup.ps1` gets them back):
`koboldcpp.exe`, `models/` (the models and the Whisper tokenizer),
`docs/raw/` (12,000+ pages), `docs/library.db`, `bridge/vendor/` (pypdf).

## Settings worth knowing (in `start.bat`)

- `--gpulayers 28` (everyday): how much of the model is on the GPU. Windows
  already uses ~770 MB of the card, and the GTX 970's last 0.5 GB is slow.
  Loading everything caused `CUDA error: the launch timed out`. If that error
  appears, lower it to 26; with nothing else using the GPU, 30 may work.
- `--mmprojcpu`: the image reader runs on the CPU to save video memory (an
  image takes ~8 to 10 s to read).
- `--moecpu 48` (coding): keeps the model's "experts" in RAM on the CPU, so a
  30B model runs on a 4 GB card.
- `--contextsize`: 4096 / 8192. Raising it costs video memory.

## Updating the docs library

```powershell
del docs\library.db
.\setup.ps1
```

Or run `docs\fetch_docs.py` then `docs\build_index.py` with
`C:\cybta\voice-tools\.venv\Scripts\python.exe`. About 8 minutes in total.

## Troubleshooting

| Problem | Fix |
|---|---|
| Status stays red "Offline" | KoboldCpp is still loading or crashed: look at its window. |
| `CUDA error: the launch timed out` | Lower `--gpulayers` in `start.bat` (28 → 26). Close games and GPU-heavy apps. |
| Mic button greyed out | Open the page through `start.bat` (http://127.0.0.1:5002), not as a file. Allow the microphone when Chrome asks. |
| New features don't show | An old "Cygwah ears" window is running old code. `start.bat` closes it; or close it yourself. |
| "This model can't see images" | You're on the coding model. Use `start.bat`. |
| Coding model is very slow or the PC stutters | Not enough free RAM: close programs, then restart it. |
| A PDF says "no text" | It's a scan (pictures of pages). Upload a screenshot instead. |

## Honest limits

- The models don't learn from chatting: their files never change. Improvements
  come from instructions, the docs library and (planned) a self-written notebook.
- A small model makes things up, especially facts, dates and anything recent.
  It has no internet. Check anything that matters.
- The chat's memory is small (about 3,000 words on the everyday model), so long
  chats forget their beginning and long files are cut.
- Old Office formats (`.doc`, `.ppt`) and Excel files aren't read.

## Plan: teaching him web development

| Phase | What | Status |
|---|---|---|
| 1 | Web Dev personality + coding model | ✅ Done |
| 2 | Offline docs library + lookup | ✅ Done |
| 3 | Code runner: Actions, ▶ Run / Preview, self-check and fix after replies | ✅ Done |
| 4 | Study mode: "study web for 3 hours", verified lessons in `notebook/`, stops, reports | ✅ Done |
| 5 | Optional fine-tuning on a rented GPU, using the notebook as training data | Maybe |

What he learns in study mode is saved in `notebook/` as readable lesson files you
can check, edit or delete, and searched alongside the docs (see Study mode above).

## Licences of what's downloaded

- KoboldCpp: AGPL-3.0. Qwen3 models: Apache 2.0 (abliterated versions by huihui-ai).
- MDN Web Docs: prose CC-BY-SA 2.5, code samples CC0.
- TypeScript documentation: CC-BY-4.0.
- SQLite documentation: public domain. Python: PSF licence. C# (dotnet/docs): CC-BY-4.0.
- cppreference.com and the Arduino reference: CC-BY-SA 3.0.
- Tailwind CSS docs: no licence published. Kept for personal use only, and
  ignored by git so they aren't republished.
- pypdf: BSD-3-Clause. Whisper (OpenAI): MIT.
