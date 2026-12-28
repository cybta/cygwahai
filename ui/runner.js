// Phase 3: Cygwah's code checks itself.
// - JavaScript / TypeScript blocks in a reply get "▶ Run": the code runs in the locked
//   sandbox (bridge/sandbox.py, no approval needed) and the output shows under it.
// - HTML blocks get "👁 Preview", in a sealed frame (scripts run, but it can't reach
//   this page, your chats or the PC).
// - In Coder and Web Dev, he runs his own code after each reply. If it fails, he gets
//   the error and fixes it, up to MAX_FIX_ROUNDS times per message from you.
// Loaded after app.js and actions.js; uses: settings, save, currentChat, renderMessages,
// generate, Actions.
(function () {
  const RUNNABLE = new Set(['js', 'javascript', 'mjs', 'ts', 'typescript', 'gdscript', 'gd', 'sql', 'sqlite']);
  // Python and C++ run on a Mac only (bridge/macrun.py): ▶ Run, but no self-check.
  const MAC_ONLY = new Set(['python', 'py', 'cpp', 'c++']);
  if (/Mac/.test(navigator.platform)) MAC_ONLY.forEach((l) => RUNNABLE.add(l));
  const GD = new Set(['gdscript', 'gd']);
  const SQL = new Set(['sql', 'sqlite']);
  // SQL is self-checked only if it makes its own tables (it runs on an empty database).
  const STANDALONE_SQL = /\bcreate\s+table\b/i;
  // GDScript runs in Godot 4.8 (bridge/sandbox.py) only if it stands alone: extends SceneTree.
  const STANDALONE_GD = /^\s*extends\s+(SceneTree|MainLoop)\b/m;
  // Code that needs a browser or packages: the sandbox can't run it, so don't self-check it.
  const NEEDS_BROWSER = /\b(document|window|localStorage|sessionStorage|navigator|HTMLElement|requestAnimationFrame|alert\(|React|useState|useEffect|JSX)\b|from\s+['"](?!node:)[^'"]+['"]|require\(\s*['"](?!node:)/;
  const MAX_FIX_ROUNDS = 2;
  const SELF_CHECK_PRESETS = new Set(['coder', 'webdev']);

  const toggle = document.getElementById('autoCheck');
  if (settings.autoCheck === undefined) settings.autoCheck = true;
  toggle.checked = settings.autoCheck;
  toggle.onchange = () => { settings.autoCheck = toggle.checked; save(); };

  let token = null;
  async function key() {
    if (token) return token;
    const r = await fetch('/api/actions/info', { cache: 'no-store' });
    if (!r.ok) return null;
    token = (await r.json()).token;
    return token;
  }

  async function runCode(code, lang) {
    const k = await key();
    if (!k) throw new Error('Running code only works on the PC itself.');
    const r = await fetch('/api/actions/sandbox', {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Cygwah-Token': k },
      body: JSON.stringify({ code, lang }),
    });
    const j = await r.json().catch(() => ({}));
    if (r.status === 403) token = null;           // the ears restarted: get the new key next time
    if (!r.ok) throw new Error(j.detail || `Failed (${r.status})`);
    return j;
  }

  // The fenced code blocks of a reply, in the same order the page shows them.
  function blocks(m) {
    const text = window.Actions.displayText(m) || '';
    const out = [];
    const re = /^[ \t]*```[ \t]*([\w+#.-]*)[^\n]*\n([\s\S]*?)^[ \t]*```/gm;
    let x;
    while ((x = re.exec(text))) out.push({ lang: x[1].toLowerCase(), code: x[2] });
    return out;
  }

  // ---------- Buttons and results under code blocks ----------
  function decorate(row, m) {
    const list = blocks(m);
    row.querySelectorAll('.content .code').forEach((el, i) => {
      const b = list[i];
      if (!b) return;
      const head = el.querySelector('.code-head');
      if (RUNNABLE.has(b.lang)) head.insertBefore(btn('▶ Run', () => runOne(m, i, b, el)), head.lastChild);
      if (b.lang === 'html') head.insertBefore(btn('👁 Preview', () => preview(el, b.code)), head.lastChild);
      if (m.runs?.[i]) showRun(el, m.runs[i]);
    });
  }

  function btn(label, onClick) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'run-code';             // not "copy-code": that class copies on click
    b.textContent = label;
    b.onclick = onClick;
    return b;
  }

  async function runOne(m, i, b, el) {
    showRun(el, { running: true });
    let r;
    try { r = await runCode(b.code, b.lang); } catch (e) { r = { ok: false, output: e.message }; }
    m.runs = m.runs || {};
    m.runs[i] = { ok: r.ok, output: r.output, seconds: r.seconds };
    save();
    showRun(el, m.runs[i]);
    return r;
  }

  function showRun(el, r) {
    el.querySelector('.run-out')?.remove();
    const box = document.createElement('div');
    box.className = 'run-out ' + (r.running ? 'running' : r.ok ? 'ok' : 'bad');
    const head = r.running ? 'Running…' : r.ok ? `✓ Ran fine${r.seconds ? ` (${r.seconds} s)` : ''}` : '✗ Failed';
    box.innerHTML = `<div class="run-head"></div><pre></pre>`;
    box.querySelector('.run-head').textContent = head;
    box.querySelector('pre').textContent = r.running ? '' : (r.output || '(no output)');
    el.appendChild(box);
  }

  function preview(el, html) {
    const old = el.querySelector('.html-preview');
    if (old) { old.remove(); return; }
    const f = document.createElement('iframe');
    f.className = 'html-preview';
    f.setAttribute('sandbox', 'allow-scripts');   // no same-origin: it can't touch this page
    f.srcdoc = html;
    el.appendChild(f);
  }

  // ---------- Self-check after a reply ----------
  function onUserMessage(chat) { chat.fixRounds = 0; }

  async function afterReply(chat, msg) {
    if (!settings.autoCheck || !SELF_CHECK_PRESETS.has(settings.preset) || window.Actions.has(msg)) return;
    const todo = blocks(msg).map((b, i) => ({ ...b, i }))
      .filter((b) => GD.has(b.lang) ? STANDALONE_GD.test(b.code)
        : SQL.has(b.lang) ? STANDALONE_SQL.test(b.code)
        : RUNNABLE.has(b.lang) && !MAC_ONLY.has(b.lang) && !NEEDS_BROWSER.test(b.code) && b.code.trim().length > 30)
      .slice(0, 3);
    if (!todo.length || !(await key())) return;
    const failed = [];
    for (const b of todo) {
      let r;
      try { r = await runCode(b.code, b.lang); } catch (e) { return; }   // sandbox unavailable: skip quietly
      msg.runs = msg.runs || {};
      msg.runs[b.i] = { ok: r.ok, output: r.output, seconds: r.seconds };
      if (!r.ok) failed.push({ n: todo.indexOf(b) + 1, out: r.output });
    }
    save();
    if (currentChat() === chat) renderMessages();
    // He fixed a bug the self-check caught: remember the mistake (notebook/mistakes.md),
    // so it's shown to him in later chats and study sessions.
    if (!failed.length && chat.lastFail && !chat.private) {   // private chats teach him nothing
      fetch('/api/notebook/mistake', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(chat.lastFail) }).catch(() => {});
      chat.lastFail = null;
    }
    if (failed.length) {
      const ask = chat.messages.filter((m) => m.role === 'user' && !m.kind).at(-1)?.content || 'code';
      const why = (failed[0].out.match(/\b\w*Error\b[^\n]*/) || [failed[0].out.split('\n').pop() || 'failed'])[0];
      chat.lastFail = { topic: ask.slice(0, 60), text: why.slice(0, 200) + ' (fixed after the self-check)' };
    }
    if (!failed.length || (chat.fixRounds || 0) >= MAX_FIX_ROUNDS) return;
    chat.fixRounds = (chat.fixRounds || 0) + 1;
    const tail = (s) => s.split('\n').slice(-25).join('\n');
    chat.messages.push({
      role: 'user', kind: 'result',
      content: `[Self-check: I ran your code and ${failed.length > 1 ? 'some of it' : 'it'} failed]\n` +
        failed.map((f) => `Code block ${f.n}:\n${tail(f.out)}`).join('\n\n') +
        '\n\nFix the problem and send the complete corrected code. Keep the explanation short.',
    });
    save();
    await generate(chat);
  }

  window.Runner = { decorate, afterReply, onUserMessage, runCode };
})();
