// Cygwah's docs library: before a Web Dev or Coder reply, search the offline docs
// (MDN, TypeScript, Tailwind) through the bridge and hand the best sections to the
// model with the question. Replies then show which docs were used.
// Loaded after app.js; uses its globals: settings, PRESETS, ctxLimit, save.
(function () {
  let available = false;
  const toggle = document.getElementById('docsLookup');
  const note = document.getElementById('docsNote');

  if (settings.docsLookup === undefined) settings.docsLookup = true;
  toggle.checked = settings.docsLookup;
  toggle.onchange = () => { settings.docsLookup = toggle.checked; save(); };

  async function check() {
    if (location.protocol === 'file:') return setNote('Needs the page opened by start.bat.');
    try {
      const j = await (await fetch('/api/docs/search?q=fetch&max=300')).json();
      available = !!j.ready;
      setNote(available ? 'Library installed: MDN, TypeScript and Tailwind docs.'
        : 'Library not installed: run docs\\fetch_docs.py, then docs\\build_index.py.');
    } catch {
      setNote('Library unavailable (the ears server is not running).');
    }
  }
  const setNote = (t) => { note.textContent = t; };

  const enabled = () => available && settings.docsLookup && PRESETS[settings.preset]?.lookup;

  async function lookup(chat) {
    if (!enabled()) return [];
    // A reply that continues after an action result: the docs were already looked up.
    if (chat.messages.at(-2)?.kind === 'result') return [];
    const asks = chat.messages.filter((m) => m.role === 'user' && m.content && !m.kind);
    const last = asks.at(-1)?.content || '';
    if (!last) return [];
    // A short follow-up ("and with grid?") is searched together with the question before it.
    const q = last.length < 60 && asks.length > 1 ? asks.at(-2).content + ' ' + last : last;
    // Leave room for the reply, the instructions and some of the chat.
    const max = Math.min(4500, Math.floor((ctxLimit - settings.maxTokens - 1400) * 3.2));
    if (max < 600) return [];
    try {
      const url = `/api/docs/search?q=${encodeURIComponent(q.slice(0, 1500))}&max=${max}`;
      return (await (await fetch(url)).json()).results || [];
    } catch {
      return [];
    }
  }

  function asPrompt(refs) {
    if (!refs?.length) return '';
    return '\n\nReference documentation from your offline library, found for this question. ' +
      'Use it as the source of truth where it applies, and ignore parts that do not:\n\n' +
      refs.map((r, i) => `[${i + 1}] ${r.source}: ${r.title}${r.heading ? ' > ' + r.heading : ''}\n${r.text}`).join('\n\n');
  }

  function renderSources(sources) {
    const wrap = document.createElement('span');
    wrap.className = 'sources';
    wrap.append('📚 ');
    sources.forEach((s, i) => {
      if (i) wrap.append(' · ');
      const a = document.createElement('a');
      a.href = s.ref;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.textContent = `${s.source}: ${s.title}`;
      a.title = (s.heading ? s.heading + ' (online page, opens the internet)' : 'Online page, opens the internet');
      wrap.appendChild(a);
    });
    return wrap;
  }

  window.Library = { lookup, asPrompt, renderSources };
  check();
})();
