// Cygwah's hands: he can list, read, write and delete files and run commands, but only
// inside the workspace folder (bridge/actions.py enforces that). Every command, write
// and delete waits for your click; reading, listing and changing folder (cd) don't.
//
// Protocol: a reply may contain action blocks (```run, ```list, ```read, ```write <path>,
// ```delete). They form a queue that runs in order. If one fails or you deny one, the
// rest is skipped. Then all the results go back to him in one message and he carries
// on, up to MAX_STEPS times in a row.
// Loaded after app.js; uses its globals: chats, settings, save, ctxLimit, currentChat,
// renderMessages, generate.
(function () {
  const AUTO = new Set(['cd', 'list', 'read']);
  const MAX_STEPS = 25;
  const OPEN = /^```(run|list|read|write|append|delete|voicelines)(?![\w-])[ \t]*(.*)$/;
  const CD_ONLY = /^(?:cd|chdir|Set-Location)(?:\s+-Path)?\s+["']?([^"';&|]+?)["']?\s*;?$/i;
  const CD_FIRST = /^(?:cd|chdir|Set-Location)\s+["']?([^"';&|\s]+)["']?\s*(?:&&|;)\s*([\s\S]+)$/i;
  let info = null;                 // { workspace, token } from the bridge
  const oldFiles = new Map();      // action key -> file content before a write (for the diff)

  const toggle = document.getElementById('actionsOn');
  const note = document.getElementById('actionsNote');
  settings.actions = true;          // always on: an older saved "off" is overridden
  toggle.checked = true;
  toggle.disabled = true;

  // ---------- Trusted folders: permission once per project folder ----------
  // settings.trust = { files: ['fireworks-test', …], commands: [...] }. A project is the
  // top folder under the workspace ('.' = the whole workspace). Risky commands (deleting,
  // system changes, paths outside) always ask, trusted or not.
  if (!settings.trust) settings.trust = { files: [], commands: [] };
  const trustList = document.getElementById('trustList');
  const projectOf = (p) => { const n = norm(p || '.'); return n === '.' ? '.' : n.split('/')[0]; };
  const projectName = (p) => (p === '.' ? 'the whole workspace' : p + '/');
  const fileStep = (a) => a.type === 'write' || a.type === 'append' || a.type === 'delete';
  const risky = (cmd) => warnings(cmd).some((w) => w.startsWith('⚠'));
  const stepProject = (a) => projectOf(a.type === 'run' ? a.cwd : a.path);
  function trusted(a) {
    if (info?.trustFiles && fileStep(a)) return true;       // config.json: actions.allowFileChanges
    const list = fileStep(a) ? settings.trust.files : a.type === 'run' && !risky(a.cmd) ? settings.trust.commands : null;
    return !!list && (list.includes('.') || list.includes(stepProject(a)));
  }
  function grant(kind, project) {
    if (!settings.trust[kind].includes(project)) settings.trust[kind].push(project);
    save();
    renderTrust();
  }
  function renderTrust() {
    trustList.innerHTML = '';
    for (const kind of ['files', 'commands']) {
      for (const p of settings.trust[kind]) {
        const row = document.createElement('div');
        row.className = 'trust-row';
        row.innerHTML = `<span>${kind === 'files' ? '✏ File changes' : '⚡ Commands'} in <b></b> without asking</span>`;
        row.querySelector('b').textContent = projectName(p);
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'ghost';
        b.textContent = 'Revoke';
        b.onclick = () => { settings.trust[kind] = settings.trust[kind].filter((x) => x !== p); save(); renderTrust(); };
        row.appendChild(b);
        trustList.appendChild(row);
      }
    }
    if (!trustList.children.length) trustList.innerHTML = '<div class="field-note">No trusted folders: he asks before every command and file change.</div>';
  }
  const enabled = () => !!info && settings.actions;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const rid = () => Math.random().toString(36).slice(2);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  async function init() {
    renderTrust();
    if (location.protocol === 'file:') { note.textContent = 'Needs the page opened by start.bat.'; return; }
    try {
      const r = await fetch('/api/actions/info', { cache: 'no-store' });
      const j = await r.json();
      if (!r.ok) { note.textContent = j.detail || 'Unavailable.'; toggle.disabled = true; return; }   // e.g. from a phone
      info = j;
      window.VoiceLines.init(api);              // voice-tools projects he can write dialogue for
      note.textContent = `Workspace: ${info.workspace}. He can't touch anything outside it.`;
    } catch {
      note.textContent = 'Unavailable: the ears server is not running.';
    }
  }

  async function api(path, body) {
    const headers = { 'X-Cygwah-Token': info.token };
    const opts = body === undefined ? { headers }
      : { method: 'POST', headers: { ...headers, 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    const r = await fetch('/api/actions/' + path, opts);
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : `Failed (${r.status})`);
    return j;
  }

  // ---------- What Cygwah is told ----------
  function prompt(chat) {
    if (!enabled()) return '';
    const shell = /Mac/.test(navigator.platform) ? 'zsh' : 'PowerShell';
    const F = '```';
    const cwd = chat?.cwd && chat.cwd !== '.' ? chat.cwd : '';
    return `\n\nYOU CAN ACT ON THE USER'S PC, but only inside the workspace folder ${info.workspace}. ` +
      `Nothing outside it can be reached. CURRENT FOLDER: ${cwd ? cwd + '/ (inside the workspace)' : 'the workspace root'}. ` +
      `Like a terminal, a cd changes the current folder and it stays changed for later replies; ` +
      `commands run there and paths are relative to it.\n` +
      `WHEN TO ACT: use action blocks ONLY when the user asks you to do something on their PC, such as ` +
      `create, change, read, run, install or delete files, folders, projects or commands. ` +
      `For everything else (stories, questions, explanations, chat, advice, code they only want to see) ` +
      `just answer in normal text with NO action blocks. Never create a project the user did not ask for, ` +
      `and only use a tool or framework (Vite, React, Godot...) when the user asks for one or the task really needs it.\n` +
      `To act, put action blocks in your reply. ` +
      `They run in order after your reply ends, and all their results come back to you in the next message. ` +
      `The actions (the paths and commands below are placeholders, replace them with what the task needs):\n` +
      `${F}run\n<${shell} command>\n${F}\n` +
      `runs a ${shell} command. Commands get no keyboard input, so never use interactive prompts. ` +
      `A dev server keeps running in the background and you get its address.\n` +
      `${F}run\ncd <folder>\n${F}\nchanges the current folder (no permission needed). After a command creates a project folder, cd into it before installing.\n` +
      `${F}list\n<folder>\n${F}\nlists a folder.\n` +
      `${F}read\n<folder>/<file>\n${F}\nshows a file.\n` +
      `${F}write <folder>/<file>\n(the complete new content of the file)\n${F}\ncreates or replaces a file.\n` +
      `${F}append <folder>/<file>\n(more lines for the end of the file)\n${F}\nadds to the end of an existing file.\n` +
      `${F}delete\n<folder>/<file>\n${F}\ndeletes a file or folder.\n` +
      `Example: "make a folder called notes with a todo list in it" is answered with\n` +
      `${F}run\nmkdir notes\n${F}\n${F}write notes/todo.txt\n- buy milk\n- call mom\n${F}\n` +
      `Put one command in each run block, and always give a write block the real file content.\n` +
      `Rules: always write whole files, never "..." or partial snippets. Read a file before you change it, ` +
      `and don't write files into a project before the command that creates it has run: scaffold first, then look at the result. ` +
      `If a step fails, the steps after it are skipped and you get the error: fix it and continue. ` +
      `The user approves every run, write and delete; if they deny one, stop and ask what they want. ` +
      `Keep going until the task is done, then reply with a short summary and no action blocks. ` +
      `You really can read and change these files through the actions: never say you can't access them. ` +
      `Create and change files ONLY with ${F}write, never with echo, Set-Content or other commands. ` +
      `A reply holds at most about ${Math.floor(replyTokens() / 9)} lines of code. For a longer file, write the first part ` +
      `(about 120 lines) with ${F}write, then add the rest with ${F}append <same path> blocks, one per reply. ` +
      (shell === 'zsh' ? `This is a Mac: use zsh commands.` : `Use PowerShell syntax (mkdir name, not mkdir -p).`) +
      window.VoiceLines.prompt(chat?.messages.filter((m) => m.role === 'user' && !m.kind).at(-1)?.content);
  }

  // ---------- Reading his reply ----------
  function norm(p) {
    const out = [];
    for (const s of String(p).replace(/\\/g, '/').split('/')) {
      if (!s || s === '.') continue;
      if (s === '..') out.pop(); else out.push(s);
    }
    return out.join('/') || '.';
  }

  // Folders work like a terminal: each chat has a current folder (chat.cwd) that a cd
  // changes and that stays for the next replies. A cd never needs permission.
  // Paths and folders are worked out when a step runs, not when the reply is read.
  function enter(cwd, target) {
    let t = String(target).trim().replace(/^["']|["']$/g, '');
    const ws = info?.workspace || '';
    if (ws && t.toLowerCase().startsWith(ws.toLowerCase())) t = '/' + t.slice(ws.length);   // full Windows path
    if (/^[A-Za-z]:[\\/]/.test(t)) return null;                                              // somewhere else
    if (/^[\\/~]/.test(t)) return norm(t.replace(/^~/, ''));                                  // from the workspace root
    const n = norm(t);
    if (n === '.') return cwd;
    if (cwd !== '.' && (n === cwd || n.startsWith(cwd + '/'))) return n;                    // already from the root
    if (cwd === n || cwd.endsWith('/' + n)) return cwd;                                     // already there
    return norm(cwd === '.' ? n : `${cwd}/${n}`);
  }
  function inCwd(cwd, p) {
    const n = norm(p);
    if (cwd === '.' || n === cwd || n.startsWith(cwd + '/')) return n;
    return norm(`${cwd}/${n}`);
  }

  function parseAll(text) {
    const lines = (text || '').split('\n');
    const actions = [];
    let first = -1;
    const cdStep = (to, truncated) => actions.push({ type: 'cd', to, truncated });
    for (let i = 0; i < lines.length; i++) {
      const m = OPEN.exec(lines[i].trim());
      if (!m) continue;
      if (first < 0) first = i;
      const [, type, head] = m;
      const md = (type === 'write' || type === 'append') && /\.(md|mdx|markdown)$/i.test(head.trim());
      let end = -1;
      for (let k = i + 1; k < lines.length; k++) {
        if (!md && OPEN.test(lines[k].trim())) break;
        if (lines[k].trim() === '```') { end = k; if (!md) break; }
      }
      const truncated = end < 0;                // the reply ended inside this block
      const body = lines.slice(i + 1, truncated ? lines.length : end).join('\n');
      i = truncated ? lines.length : end;

      if (type === 'run') {
        const ls = body.split('\n');
        if (/^cd:\s*/i.test((ls[0] || '').trim())) cdStep(ls.shift().trim().replace(/^cd:\s*/i, '') || '.', false);
        let cmd = ls.join('\n').trim();
        let cd = CD_ONLY.exec(cmd);
        if (cd) { cdStep(cd[1], truncated); cmd = ''; }
        while ((cd = CD_FIRST.exec(cmd))) { cdStep(cd[1], false); cmd = cd[2].trim(); }   // "cd x && npm i"
        if (cmd) actions.push({ type, cmd, truncated });
      } else if (type === 'voicelines') {
        actions.push({ type, ...window.VoiceLines.parse(head, body), truncated });
      } else if (type === 'write' || type === 'append') {
        let path = head.trim(), content = body;
        if (!path) { const nl = body.indexOf('\n'); path = body.slice(0, nl).trim(); content = body.slice(nl + 1); }
        actions.push({ type, path, content: content.replace(/\n?$/, '\n'), truncated });
      } else {
        actions.push({ type, path: head.trim() || body.trim().split('\n')[0] || '.', truncated });
      }
    }
    return { before: (first < 0 ? text : lines.slice(0, first).join('\n')).trim(), actions };
  }

  // Older chats stored one action as m.action.
  function list(m) {
    if (!m.actions && m.action) { m.actions = [m.action]; delete m.action; }
    return m.actions || [];
  }
  const has = (m) => list(m).length > 0;
  const displayText = (m) => (has(m) ? parseAll(m.content).before : m.content);
  const label = (a) => (a.type === 'run' ? `run \`${a.cmd.split('\n')[0]}\`` : a.type === 'cd' ? `cd ${a.to}`
    : a.type === 'voicelines' ? `voicelines ${a.project} > ${a.event}` : `${a.type} ${a.path}`);

  // Fixes a step's folder and path from the chat's current folder, just before it runs.
  function resolve(chat, a) {
    if (a.resolved) return;
    a.resolved = true;
    const cwd = chat.cwd || '.';
    if (a.type === 'run') a.cwd = cwd;
    else if (a.type !== 'cd' && a.type !== 'voicelines') a.path = inCwd(cwd, a.path);
  }

  // ---------- The queue ----------
  function onUserMessage(chat) {
    chat.steps = 0;
    for (const m of chat.messages) {
      for (const a of list(m)) if (a.status === 'pending' || a.status === 'queued') a.status = 'skipped';
      if (has(m)) m.finished = true;
    }
  }

  async function afterReply(chat, msg) {
    if (!enabled() || msg.error) return;
    const { actions } = parseAll(msg.content);
    if (!actions.length) return;
    msg.actions = actions.map((a) => ({ ...a, key: rid(), status: 'queued' }));
    save();
    await advance(chat, msg);
  }

  async function advance(chat, msg) {
    for (const a of msg.actions) {
      if (a.status !== 'queued') continue;
      resolve(chat, a);
      if (a.truncated) {
        a.status = 'error';
        a.error = 'Cut off: the reply hit its length limit inside this step, so it was not run.';
        a.result = `[${label(a)}: NOT run, your reply ran out of room inside it. ` +
          (a.type === 'write' || a.type === 'append'
            ? `Split the file: write only the first part (about 120 lines) now, then add the rest with append blocks in your next replies.]`
            : 'Send it again in a shorter reply.]');
        // The same step cut off twice in a row: he isn't splitting it, so stop instead of looping.
        const key = `${a.type} ${a.path || a.cmd}`;
        chat.cutoffs = chat.cutoffs?.key === key ? { key, n: chat.cutoffs.n + 1 } : { key, n: 1 };
        if (chat.cutoffs.n >= 2) {
          await finish(chat, msg, false);
          chat.messages.push({ role: 'assistant', content: `*(Stopped: my reply ran out of room twice in a row while writing \`${a.path || a.cmd}\`. ` +
            'Ask me to write it in parts (first part with write, the rest with append), or raise "Max reply length" in Settings.)*' });
          chat.cutoffs = null;
          save();
          rerender(chat);
          return;
        }
        return finish(chat, msg, true);
      }
      if (AUTO.has(a.type) || msg.approveAll || trusted(a)) {
        await perform(chat, msg, a);
        if (a.status === 'error' || a.status === 'stopped') return finish(chat, msg, true);
        continue;
      }
      a.status = 'pending';
      oldFiles.delete(a.key);                   // earlier steps may have changed the file
      save();
      rerender(chat);
      return;                                   // waits for a click (approve / deny)
    }
    return finish(chat, msg, true);
  }

  async function approve(chat, msg, a, all) {
    if (msg.finished || a.status !== 'pending') return;
    if (all) msg.approveAll = true;
    await perform(chat, msg, a);
    if (a.status === 'error' || a.status === 'stopped') return finish(chat, msg, true);
    await advance(chat, msg);
  }

  function deny(chat, msg, a) {
    if (msg.finished || a.status !== 'pending') return;
    a.status = 'denied';
    a.result = `[${label(a)}: the user DENIED this. Do not retry it; ask what they want instead.]`;
    finish(chat, msg, false);
  }

  async function finish(chat, msg, carryOn) {
    if (msg.finished) return;
    msg.finished = true;
    for (const a of msg.actions) {
      if (a.status === 'queued' || a.status === 'pending') {
        a.status = 'skipped';
        a.result = `[${label(a)}: skipped because an earlier step stopped]`;
      }
    }
    await commitChanges(chat, msg);
    const text = msg.actions.map((a) => a.result).filter(Boolean).join('\n\n') +
      (msg.commits?.length ? '\n\n' + msg.commits.map((c) => `[Saved as git commit ${c.commit} in ${c.project}/]`).join('\n') : '');
    chat.messages.push({ role: 'user', kind: 'result', content: text || '[No results]' });
    chat.steps = (chat.steps || 0) + 1;
    save();
    rerender(chat);
    if (!carryOn) return;
    if (chat.steps > MAX_STEPS) {
      chat.messages.push({ role: 'assistant', content: `*(Stopped after ${MAX_STEPS} rounds in a row. Tell me how to continue.)*` });
      save();
      rerender(chat);
      return;
    }
    await generate(chat);
  }

  // After a round of file changes: one local git commit per project folder he touched,
  // so every change can be seen and undone (actions.py; his name on it, never pushed).
  async function commitChanges(chat, msg) {
    const projects = [...new Set(msg.actions.filter((a) => fileStep(a) && a.status === 'done')
      .map((a) => projectOf(a.path)).filter((p) => p !== '.'))];
    if (!projects.length) return;
    // A private chat's words stay out of the project's history too.
    const ask = chat.private ? 'Changes from an incognito chat'
      : chat.messages.filter((m) => m.role === 'user' && !m.kind).at(-1)?.content || 'changes';
    msg.commits = [];
    for (const p of projects) {
      try {
        const r = await api('commit', { path: p, message: ask.split('\n')[0].slice(0, 80) });
        if (r.commit) msg.commits.push(r);
      } catch (e) { msg.commits.push({ project: p, error: e.message }); }
    }
    save();
  }

  function commitsEl(m) {
    const el = document.createElement('div');
    el.className = 'mem-note';
    for (const c of m.commits) {
      const row = document.createElement('div');
      if (c.error) { row.textContent = `📦 Couldn't commit ${c.project}/: ${c.error}`; el.appendChild(row); continue; }
      row.textContent = c.undone ? `↩ Undid commit ${c.commit} in ${c.project}/ ` : `📦 Saved as commit ${c.commit} in ${c.project}/ (${c.summary || 'changes'}) `;
      if (!c.undone) {
        const b = document.createElement('button');
        b.type = 'button';
        b.textContent = 'Undo';
        b.title = 'Reverts this commit with a new one: nothing is lost';
        b.onclick = async () => {
          b.disabled = true;
          try { await api('undo', { project: c.project, commit: c.commit }); c.undone = true; }
          catch (e) { c.error = e.message; }
          save(); rerender(chatOf(m));
        };
        row.appendChild(b);
      }
      el.appendChild(row);
    }
    return el;
  }

  async function perform(chat, msg, a) {
    a.status = 'running';
    rerender(chat);
    try {
      if (a.type === 'cd') {
        const to = enter(chat.cwd || '.', a.to);
        if (to === null) throw new Error(`'${a.to}' is outside the workspace (${info.workspace}).`);
        chat.cwd = to;
        a.path = to;
        let exists = true;
        try { await api('list', { path: to }); } catch { exists = false; }
        const where = to === '.' ? 'the workspace root' : to + '/';
        a.done = `Now in ${where}` + (exists ? '' : " (it doesn't exist yet; the next command creates it)");
        a.result = `[Now working in ${where}${exists ? '' : ", which doesn't exist yet: the next run creates it"}]`;
      } else if (a.type === 'list') {
        a.result = `[Result of list ${a.path}]\n${(await api('list', { path: a.path })).text}`;
      } else if (a.type === 'read') {
        const t = (await api('read', { path: a.path })).text;
        const max = Math.max(1500, Math.floor((ctxLimit - replyTokens() - 1500) * 3.2 * 0.5));
        a.result = `[Result of read ${a.path}]\n${t.length > max ? t.slice(0, max) + '\n… (cut to fit memory)' : t}`;
      } else if (a.type === 'write') {
        const r = await api('write', { path: a.path, content: a.content });
        a.done = r.backup ? `Saved. The old version is backed up in ${r.backup}` : 'Created.';
        a.result = `[Result: wrote ${r.path} (${r.bytes} bytes)]`;
      } else if (a.type === 'voicelines') {
        a.result = await window.VoiceLines.perform(a);
      } else if (a.type === 'append') {
        const r = await api('append', { path: a.path, content: a.content });
        a.done = `Added ${a.content.split('\n').length - 1} lines.`;
        a.result = `[Result: added to the end of ${r.path} (now ${r.bytes} bytes)]`;
      } else if (a.type === 'delete') {
        const r = await api('delete', { path: a.path });
        a.done = `Deleted. A copy is in ${r.backup}`;
        a.result = `[Result: deleted ${r.path}]`;
      } else {
        a.result = await runJob(a);
      }
      if (a.status === 'running') a.status = 'done';
      if (fileStep(a)) chat.cutoffs = null;    // a file got through: no longer stuck
    } catch (e) {
      a.status = 'error';
      a.error = e.message;
      a.result = `[${label(a)} FAILED]\n${e.message}`;
    }
    save();
    rerender(chat);
  }

  async function runJob(a) {
    const j = await api('run', { cmd: a.cmd, cwd: a.cwd });
    a.jobId = j.id;
    a.output = [];
    let next = 0;
    const t0 = Date.now();
    for (;;) {
      await sleep(600);
      const v = await api(`job/${a.jobId}?since=${next}`);
      next = v.next;
      a.output.push(...v.lines);
      if (a.output.length > 300) a.output.splice(0, a.output.length - 300);
      a.urls = v.urls;
      a.code = v.code;
      showOutput(a);
      if (v.done) break;
      // A server that printed its address is up: leave it running and carry on.
      if (a.background || (v.urls.length && Date.now() - t0 > 3000)) { a.status = 'background'; break; }
      if (a.status === 'stopped') break;
    }
    const tail = a.output.slice(-40).join('\n') || '(no output)';
    if (a.status === 'background') {
      return `[Result: \`${a.cmd}\` keeps running in the background${a.urls.length ? ' at ' + a.urls.join(', ') : ''}]\n${tail}`;
    }
    if (a.status === 'stopped') return `[Result: the user stopped \`${a.cmd}\`]\n${tail}`;
    if (a.code !== 0) { a.status = 'error'; a.error = `Exit code ${a.code}`; }
    return `[Result: \`${a.cmd}\` finished with exit code ${a.code}]\n${tail}`;
  }

  const chatOf = (msg) => chats.find((c) => c.messages.includes(msg));
  function rerender(chat) { if (chat && currentChat() === chat) renderMessages(); }

  // ---------- Cards ----------
  const LABEL = {
    queued: 'Queued', pending: 'Waiting for you', running: 'Running…', done: '✓ Done',
    background: '● Running in the background', denied: 'Denied', error: 'Failed', skipped: 'Skipped', stopped: 'Stopped',
  };

  function warnings(cmd) {
    const w = [];
    if (/\b(npm|pnpm|yarn)\s+(i|install|add|create|update|up)\b|\bnpx\b|\bnpm\s+init\s+\S|git\s+clone|curl|wget|Invoke-WebRequest|\biwr\b/i.test(cmd)) w.push('🌐 Downloads from the internet');
    if (/\b(rm|del|erase|rmdir|rd|Remove-Item|format|Clear-Content|unlink|shred|truncate)\b|-delete\b/i.test(cmd)) w.push('⚠ Deletes files');
    if (/\bgit\s+(push|remote\s+add)\b|\bgh\s+(repo|pr|release)\b/i.test(cmd)) w.push('⚠ Uploads to the internet (GitHub or another remote)');
    if (/\b(reg|Set-ItemProperty|Set-ExecutionPolicy|shutdown|Restart-Computer|Stop-Process|taskkill|sc\.exe|netsh|Start-Process|sudo|chmod|chown|defaults|launchctl|osascript|kill|killall|pkill|diskutil)\b/i.test(cmd)) w.push('⚠ Changes system settings or other programs');
    if (/[A-Za-z]:[\\/]|\.\.[\\/]|~[\\/]|\$env:|%\w+%|\$HOME|(^|[\s"'=>])\/(?!dev\/null)/.test(cmd)) w.push('⚠ Mentions a path outside the workspace: check it carefully');
    return w;
  }

  function buttons(rows) {
    const row = document.createElement('div');
    row.className = 'act-buttons';
    for (const [text, cls, fn] of rows) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = cls;
      b.textContent = text;
      b.onclick = fn;
      row.appendChild(b);
    }
    return row;
  }

  function cards(m) {
    const wrap = document.createElement('div');
    wrap.className = 'act-list';
    const acts = list(m);
    acts.forEach((a, i) => wrap.appendChild(card(m, a, acts.slice(i + 1))));
    if (m.commits?.length) wrap.appendChild(commitsEl(m));
    return wrap;
  }

  function card(m, a, after) {
    const el = document.createElement('div');
    el.className = `act act-${a.type} st-${a.status}`;
    el.dataset.act = a.key;
    const where = a.type === 'run' ? (a.cwd && a.cwd !== '.' ? ` in ${a.cwd}/` : ' in the workspace') : '';
    const title = { cd: '📂 Go to ' + (a.path || a.to), run: '⚡ Run a command' + where, list: '📁 List ' + a.path, read: '📄 Read ' + a.path,
      write: '✏ Write ' + a.path, append: '➕ Add to the end of ' + a.path, voicelines: '🎙 Add dialogue to ' + (a.project || 'a voice project'), delete: '🗑 Delete ' + a.path }[a.type];
    el.innerHTML = `<div class="act-head"><b>${esc(title)}</b><span class="act-status">${LABEL[a.status] || a.status}</span></div>`;
    const pending = a.status === 'pending' && !m.finished;
    const more = after.filter((x) => x.status === 'queued' && !AUTO.has(x.type)).length;
    const go = (all) => approve(chatOf(m), m, a, all);
    const no = () => deny(chatOf(m), m, a);
    const allBtn = more ? [[`Approve this and the ${more} after it`, 'ghost', () => go(true)]] : [];
    // One-time permission for this project folder (not offered for risky commands).
    const proj = pending ? stepProject(a) : null;
    const trustKind = fileStep(a) ? 'files' : a.type === 'run' && !risky(a.cmd) ? 'commands' : null;
    const trustBtn = pending && trustKind
      ? [[`Always allow ${trustKind === 'files' ? 'file changes' : 'commands'} in ${projectName(proj)}`, 'ghost trust',
        () => { grant(trustKind, proj); go(false); }]]
      : [];

    if (a.type === 'run') {
      if (pending) {
        const ta = document.createElement('textarea');
        ta.className = 'act-cmd';
        ta.value = a.cmd;
        ta.rows = Math.min(6, a.cmd.split('\n').length);
        ta.spellcheck = false;
        el.appendChild(ta);
        for (const w of warnings(a.cmd)) el.insertAdjacentHTML('beforeend', `<div class="act-warn">${esc(w)}</div>`);
        const take = () => { a.cmd = ta.value.trim(); };
        el.appendChild(buttons([['Run', 'primary', () => { take(); go(false); }], ['Deny', 'ghost', no],
          ...allBtn.map(([t, c]) => [t, c, () => { take(); go(true); }]),
          ...trustBtn.map(([t, c, f]) => [t, c, () => { take(); f(); }])]));
        if (risky(a.cmd)) el.insertAdjacentHTML('beforeend', '<div class="act-note">Commands like this always ask, even in a trusted folder.</div>');
      } else {
        el.insertAdjacentHTML('beforeend', `<pre class="act-cmd-view">${esc(a.cmd)}</pre>`);
        if (a.output?.length) el.insertAdjacentHTML('beforeend', `<pre class="act-out">${esc(a.output.slice(-30).join('\n'))}</pre>`);
        const row = [];
        if (a.status === 'running') row.push(['Keep running in the background', 'ghost', () => { a.background = true; }]);
        if (a.status === 'running' || a.status === 'background') {
          for (const u of a.urls || []) row.push(['Open ' + u, 'primary', () => window.open(u, '_blank', 'noopener')]);
          if (a.urls?.length) row.push(['📸 Look at it', 'ghost', () => shoot(m, a)]);
          row.push(['Stop', 'ghost', async () => {
            try { await api(`stop/${a.jobId}`, {}); } catch { /* already gone */ }
            a.status = 'stopped'; save(); rerender(chatOf(m));
          }]);
        }
        if (row.length) el.appendChild(buttons(row));
        if (a.shot) el.appendChild(shotEl(m, a));
      }
    } else if (a.type === 'write' || a.type === 'append') {
      const box = document.createElement('div');
      box.className = 'act-diff';
      el.appendChild(box);
      if (pending) {
        showDiff(a, box);
        el.appendChild(buttons([['Apply', 'primary', () => go(false)], ['Reject', 'ghost', no], ...allBtn, ...trustBtn]));
      } else if (a.status === 'queued') {
        box.innerHTML = `<div class="act-note">${a.content.split('\n').length} lines, shown when it's this step's turn.</div>`;
      } else if (a.done) {
        box.innerHTML = `<div class="act-note">${esc(a.done)} ${a.content.split('\n').length} lines.</div>`;
      }
    } else if (a.type === 'voicelines') {
      window.VoiceLines.body(a, el, () => rerender(chatOf(m)));
      if (pending) el.appendChild(buttons([['Apply', 'primary', () => go(false)], ['Reject', 'ghost', no], ...allBtn]));
    } else if (a.type === 'delete' && pending) {
      el.insertAdjacentHTML('beforeend', '<div class="act-warn">A backup copy is kept in .cygwah-backup</div>');
      el.appendChild(buttons([['Delete', 'primary danger', () => go(false)], ['Keep it', 'ghost', no], ...allBtn, ...trustBtn]));
    } else if (a.done) {
      el.insertAdjacentHTML('beforeend', `<div class="act-note">${esc(a.done)}</div>`);
    }
    if (a.error) el.insertAdjacentHTML('beforeend', `<div class="act-warn bad">${esc(a.error)}</div>`);
    return el;
  }

  // ---------- Screenshots of his running app (bridge/screenshot.py) ----------
  async function shoot(m, a) {
    a.shot = { loading: true };
    rerender(chatOf(m));
    try { a.shot = await api('screenshot', { url: a.urls[0] }); } catch (e) { a.shot = { error: e.message }; }
    save();
    rerender(chatOf(m));
  }

  function shotEl(m, a) {
    const box = document.createElement('div');
    box.className = 'act-shot';
    if (a.shot.loading) { box.textContent = 'Taking a screenshot…'; return box; }
    if (a.shot.error) { box.textContent = '📸 ' + a.shot.error; return box; }
    const img = document.createElement('img');
    img.src = a.shot.dataUrl;
    img.alt = 'Screenshot of ' + a.shot.url;
    box.appendChild(img);
    const ask = document.createElement('button');
    ask.type = 'button';
    ask.className = 'ghost';
    ask.textContent = modelVision ? '👁 Ask Cygwah to check it' : '👁 Switch to Everyday to let him see it';
    ask.disabled = !modelVision || busy;
    ask.onclick = () => {
      // The screenshot goes to him as an image attachment, with what to look for.
      const chat = chatOf(m);
      chat.messages.push({ role: 'user', content: `Here's a screenshot of the app you built (${a.shot.url}). ` +
        'Does it look right and match what I asked for? Point out anything broken, misaligned or ugly, then fix it.',
        attachments: [{ kind: 'image', name: 'screenshot.png', dataUrl: a.shot.dataUrl, thumb: a.shot.dataUrl,
          w: a.shot.width, h: a.shot.height, tokens: 520, info: `${a.shot.width}×${a.shot.height}` }] });
      onUserMessage(chat);
      save();
      generate(chat);
    };
    box.appendChild(ask);
    return box;
  }

  function showOutput(a) {
    const el = document.querySelector(`[data-act="${a.key}"]`);
    if (!el) return;
    let pre = el.querySelector('.act-out');
    if (!pre) { pre = document.createElement('pre'); pre.className = 'act-out'; el.querySelector('.act-cmd-view')?.after(pre); }
    pre.textContent = a.output.slice(-30).join('\n');
    pre.scrollTop = pre.scrollHeight;
    // A dev server just printed its address: redraw once so the Open button appears.
    if (a.urls?.length && !el.dataset.urls) {
      el.dataset.urls = '1';
      rerender(chats.find((c) => c.messages.some((x) => list(x).includes(a))));
    }
  }

  // ---------- Before/after view of a write ----------
  async function showDiff(a, box) {
    if (a.type === 'append') {
      box.innerHTML = `<div class="act-note">Adds ${a.content.split('\n').length - 1} lines at the end:</div>`;
      box.appendChild(pre(a.content.replace(/\n$/, '').split('\n').map((l) => ['+', l])));
      return;
    }
    box.textContent = 'Loading the current file…';
    if (!oldFiles.has(a.key)) {
      try { oldFiles.set(a.key, (await api('read', { path: a.path })).text); } catch { oldFiles.set(a.key, null); }
    }
    const old = oldFiles.get(a.key);
    if (old === null) {
      box.innerHTML = `<div class="act-note">New file, ${a.content.split('\n').length} lines:</div>`;
      box.appendChild(pre(a.content.split('\n').map((l) => ['+', l])));
      return;
    }
    const d = diffLines(old.replace(/\n$/, ''), a.content.replace(/\n$/, ''));
    if (!d) { box.innerHTML = '<div class="act-note">Big file: the whole new version:</div>'; box.appendChild(pre(a.content.split('\n').map((l) => ['+', l]))); return; }
    const adds = d.filter((x) => x[0] === '+').length, dels = d.filter((x) => x[0] === '-').length;
    box.innerHTML = `<div class="act-note">Changes: <span class="add">+${adds}</span> <span class="del">−${dels}</span> lines</div>`;
    box.appendChild(pre(collapse(d)));
  }

  function diffLines(a, b) {
    const A = a.split('\n'), B = b.split('\n');
    if (A.length * B.length > 400000) return null;
    const n = A.length, m = B.length;
    const dp = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
    for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) {
      dp[i][j] = A[i] === B[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
    const out = [];
    let i = 0, j = 0;
    while (i < n && j < m) {
      if (A[i] === B[j]) { out.push([' ', A[i]]); i++; j++; }
      else if (dp[i + 1][j] >= dp[i][j + 1]) out.push(['-', A[i++]]);
      else out.push(['+', B[j++]]);
    }
    while (i < n) out.push(['-', A[i++]]);
    while (j < m) out.push(['+', B[j++]]);
    return out;
  }

  // Unchanged stretches longer than 6 lines are folded, keeping 2 lines around each change.
  function collapse(d) {
    const keep = d.map((x, i) => x[0] !== ' ' || d.slice(Math.max(0, i - 2), i + 3).some((y) => y[0] !== ' '));
    const out = [];
    for (let i = 0; i < d.length;) {
      if (keep[i]) { out.push(d[i++]); continue; }
      let j = i;
      while (j < d.length && !keep[j]) j++;
      if (j - i > 6) out.push(['…', `${j - i} unchanged lines`]); else out.push(...d.slice(i, j));
      i = j;
    }
    return out;
  }

  function pre(lines) {
    const p = document.createElement('pre');
    p.className = 'diff';
    p.innerHTML = lines.map(([k, l]) =>
      `<span class="${k === '+' ? 'add' : k === '-' ? 'del' : k === '…' ? 'fold' : 'ctx'}">${k === '…' ? '⋯ ' : k + ' '}${esc(l)}</span>`).join('');
    return p;
  }

  // ---------- Result messages ----------
  function renderResult(m) {
    const d = document.createElement('details');
    d.className = 'act-result';
    const n = (m.content.match(/^\[/gm) || []).length;
    const first = m.content.split('\n')[0].replace(/^\[(Result(?: of)?:? ?)?|\]$/g, '');
    d.innerHTML = `<summary>↳ ${esc(n > 1 ? `${n} results (click to see them)` : first)}</summary><pre></pre>`;
    d.querySelector('pre').textContent = m.content;
    return d;
  }

  window.Actions = { prompt, afterReply, onUserMessage, cards, has, displayText, renderResult, enabled, parseAll };
  init();
})();
