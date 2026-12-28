// Phase 4: study mode. Tell Cygwah "study web for 3 hours" (or "learn TypeScript for
// 45 minutes") and he studies on his own in the ears server (bridge/study.py): docs →
// lesson → self-testing code → sandbox → fix → notebook. He stops by himself when the
// time is up; this card shows his progress, a Stop button, and the report at the end.
// It keeps going with the page closed; reopen the chat to see where he is.
// Loaded after app.js; uses: chats, save, currentChat, renderMessages, renderMarkdown.
(function () {
  const INTENT = /\b(study|studying|learn|learning|practice|practise|train)\b/i;
  const DURATION = /(\d+(?:[.,]\d+)?)\s*(h|hr|hrs|hour|hours|m|min|mins|minute|minutes)\b/i;
  const AREAS = { javascript: ['JavaScript'], js: ['JavaScript'], typescript: ['TypeScript'], ts: ['TypeScript'],
    html: ['HTML'], css: ['CSS'], tailwind: ['Tailwind'], gdscript: ['GDScript'], godot: ['Godot', 'GDScript'],
    sql: ['SQL'], sqlite: ['SQL'],
    python: ['Python'], 'c++': ['C++'], cpp: ['C++'], 'c#': ['C#'], csharp: ['C#'], arduino: ['Arduino'] };
  const ALL_WORDS = /^(web|webdev|everything|all|coding|programming|frontend|front-end|it|stuff|things)$/i;
  const FILLER = /^(the|some|a|an|bit|more|about|me|my|your|of|and|on|in|with|next|up|again|hard|to|how)$/i;
  const SUBJECTS = 'web (HTML, CSS, Tailwind, JavaScript, TypeScript), SQL, Python, C++, C#, Arduino and Godot (GDScript and the engine)';
  let token = null, timer = null;

  function parse(text) {
    const t = text.trim();
    if (!INTENT.test(t) || t.endsWith('?')) return null;       // a question about studying isn't an order
    const d = DURATION.exec(t);
    if (!d) return null;
    const minutes = parseFloat(d[1].replace(',', '.')) * (/^h/i.test(d[2]) ? 60 : 1);
    const words = t.toLowerCase().match(/(?<![\w+#])(javascript|js|typescript|ts|html|css|tailwind|gdscript|godot|sql|sqlite|python|c\+\+|cpp|c#|csharp|arduino)(?![\w+#])/g) || [];
    const focus = [...new Set(words.flatMap((w) => AREAS[w]))];       // none named ("web") = everything web
    if (focus.length && /\bweb\b/i.test(t)) {                        // "study web and sql"
      for (const a of ['HTML', 'CSS', 'Tailwind', 'JavaScript', 'TypeScript']) if (!focus.includes(a)) focus.push(a);
    }
    if (!focus.length) {
      // "study rust for 2 hours": a subject he has no docs or syllabus for. Say so, don't guess.
      const subject = (/\b(?:study|studying|learn|learning|practice|practise|train)\s+(.+?)\s+for\b/i.exec(t)?.[1] || '')
        .split(/\s+/).filter((w) => w && !FILLER.test(w) && !ALL_WORDS.test(w));
      if (subject.length) return { minutes, unknown: subject.join(' ') };
      return { minutes, focus: ['HTML', 'CSS', 'Tailwind', 'JavaScript', 'TypeScript'] };
    }
    return { minutes, focus };
  }

  async function api(path, body) {
    if (!token) {
      const r = await fetch('/api/actions/info', { cache: 'no-store' });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'Study mode only works on the PC itself.');
      token = (await r.json()).token;
    }
    const opts = body === undefined ? { headers: { 'X-Cygwah-Token': token } }
      : { method: 'POST', headers: { 'X-Cygwah-Token': token, 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    const r = await fetch('/api/actions/study/' + path, opts);
    if (r.status === 403) token = null;
    if (!r.ok) throw new Error('Study mode is unavailable (restart Cygwah).');
    return r.json();
  }

  // Called by send(): true if the message started a study session (no normal reply then).
  async function maybeStart(chat, text) {
    const p = parse(text);
    if (!p) return false;
    if (p.unknown) {
      chat.messages.push({ role: 'assistant', content: `I can't study **${p.unknown}** yet: I have no docs or syllabus for it. I can study ${SUBJECTS}. ` +
        'For example: "study godot for 1 hour" or "learn typescript for 30 minutes".' });
      save();
      renderMessages();
      return true;
    }
    const what = p.focus.join(', ');
    const msg = { role: 'assistant', content: `📚 Studying **${what}** for **${fmt(p.minutes * 60)}**. I'll stop by myself when the time is up.`, study: { state: null } };
    chat.messages.push(msg);
    save();
    renderMessages();
    try {
      msg.study.state = await api('start', { minutes: p.minutes, focus: p.focus });
      msg.study.id = msg.study.state.id;
    } catch (e) {
      msg.study.error = e.message;
    }
    save();
    if (currentChat() === chat) renderMessages();
    poll();
    return true;
  }

  function fmt(sec) {
    sec = Math.max(0, Math.round(sec));
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60);
    return h ? `${h} h ${m ? m + ' min' : ''}`.trim() : m ? `${m} min` : `${sec} s`;
  }

  // ---------- Live progress ----------
  function poll() {
    if (timer) return;
    timer = setInterval(async () => {
      const live = chats.flatMap((c) => c.messages).filter((m) => m.study && !m.study.done && !m.study.error);
      if (!live.length) { clearInterval(timer); timer = null; return; }
      let s;
      try { s = await api('status'); } catch { return; }
      for (const m of live) {
        if (s.id && m.study.id && s.id !== m.study.id) { m.study.done = true; continue; }   // an older session
        m.study.state = s;
        if (!s.running && s.step === 'finished') m.study.done = true;
        const el = document.querySelector(`[data-study="${m.study.id}"]`);
        if (el) el.replaceWith(card(m));
      }
      save();
    }, 3000);
  }

  function card(m) {
    const s = m.study.state || {};
    const el = document.createElement('div');
    el.className = 'study-card' + (m.study.done ? ' done' : '');
    el.dataset.study = m.study.id || 'new';
    if (m.study.error) {
      el.innerHTML = `<div class="act-warn bad"></div>`;
      el.firstChild.textContent = m.study.error;
      return el;
    }
    const ls = s.lessons || [];
    const count = (re) => ls.filter((l) => re.test(l.result)).length;
    const ok = count(/✅/), bad = count(/❌/), notes = count(/📖/);
    if (!m.study.done) {
      const total = (s.minutes || 1) * 60, left = s.left ?? total;
      const pct = Math.min(100, Math.round(((total - left) / total) * 100));
      el.innerHTML = `
        <div class="study-head"><b>📚 Studying</b><span>${fmt(left)} left</span></div>
        <div class="study-bar"><i style="width:${pct}%"></i></div>
        <div class="study-now"></div>
        <div class="study-count">✅ ${ok} verified · ❌ ${bad} not verified · 📖 ${notes} notes</div>
        <pre class="study-log"></pre>`;
      el.querySelector('.study-now').textContent = s.topic ? `${s.topic}: ${s.step}` : (s.step || 'Starting…');
      el.querySelector('.study-log').textContent = (s.log || []).slice(-6).join('\n');
      const stop = document.createElement('button');
      stop.type = 'button';
      stop.className = 'ghost';
      stop.textContent = 'Stop studying';
      stop.onclick = async () => { stop.disabled = true; stop.textContent = 'Stopping after this step…'; try { await api('stop', {}); } catch { /* shown on the next poll */ } };
      el.appendChild(stop);
      poll();
    } else {
      el.innerHTML = '<div class="study-head"><b>📚 Study session finished</b></div><div class="study-report content"></div><div class="study-files"></div>';
      el.querySelector('.study-report').innerHTML = window.renderMarkdown((s.report || 'No report.').replace(/^# .*\n/, ''));
      const files = el.querySelector('.study-files');
      for (const l of ls) {
        const a = document.createElement('a');
        a.href = '/notebook/lessons/' + encodeURIComponent(l.file.split(/[\\/]/).pop());
        a.target = '_blank';
        a.textContent = `${l.result.split(' ')[0]} ${l.topic}`;
        files.appendChild(a);
      }
      if (s.notebook) files.insertAdjacentHTML('beforeend', `<div class="field-note">Notebook: ${s.notebook.lessons} lessons in ${s.notebook.folder}</div>`);
    }
    return el;
  }

  // Reopened page: pick up sessions still running.
  document.addEventListener('DOMContentLoaded', () => { if (chats.some((c) => c.messages.some((m) => m.study && !m.study.done))) poll(); });

  window.Study = { maybeStart, card, parse };
})();
