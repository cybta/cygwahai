// Story characters you write once and reuse (characters/<id>.md on the PC, bridge/characters.py).
//   /story mira tom: they find a stowaway   → new Storyteller chat with Mira's and Tom's sheets
//   /story mira tom                         → same, then waits for your first direction
//   /story a heist in 1920s Chicago         → new Storyteller chat, no saved characters
// Names are the file name (mira-vasquez) or any word of the "# Name" heading (mira).
// Before a colon every word is a name; without one, the leading words that are names are.
// The sheets are copied into the chat (chat.cast), so the story stays the same even if you
// edit the files later, and the phone gets them with the chat. Edit them in ⚙ Settings → Characters.
// Loaded after app.js; uses: USER_NAME, applyPreset.
(function () {
  const CMD = /^\/story\b\s*/i;
  const FILLER = new Set(['and', '&', 'with']);
  const MAX_SHEET = 1500;                       // chars per sheet sent to the model (~470 tokens)
  const TEMPLATE = '# Full Name\n- Age:\n- Looks:\n- Personality:\n- Hobbies:\n- Speech:\n- History:\n- Relationships:\n';
  let list = [];
  const $ = (id) => document.getElementById(id);
  const pick = $('charPick'), box = $('charText'), note = $('charNote');
  const saveBtn = $('charSave'), delBtn = $('charDelete');

  function load() {
    if (location.protocol === 'file:') return Promise.resolve(false);
    return fetch('/api/characters', { cache: 'no-store' })
      .then((r) => r.json())
      .then((j) => { list = j.characters || []; fillPicker(); return true; })
      .catch(() => { note.textContent = 'Unavailable: the ears server is not running.'; return false; });
  }

  const tokens = (s) => Math.ceil(s.length / 3.2);
  const words = (s) => s.toLowerCase().split(/[\s,]+/).filter(Boolean);
  function find(word) {
    word = word.toLowerCase().replace(/[^a-z0-9-]/g, '');
    if (!word || FILLER.has(word)) return null;
    return list.find((c) => c.id === word) ||
      list.find((c) => words(c.name).some((w) => w.replace(/[^a-z0-9-]/g, '') === word)) || null;
  }

  // "/story …" → { text, cast, missing }, or null when it isn't a story command.
  async function parse(text) {
    if (!CMD.test(text)) return null;
    text = text.replace(CMD, '').replace(/^:\s*/, '');
    const ok = await load();                     // fresh: you may have edited the files in Notepad
    const cast = [], missing = [];
    const add = (c) => { if (!cast.some((x) => x.id === c.id)) cast.push(c); };
    const colon = text.indexOf(':');
    const before = colon > 0 ? words(text.slice(0, colon)) : [];
    // "mira, tom: direction". A colon in the story itself ("Title: The Long Night") isn't a
    // cast list: a list has a known name in it, or is only a few words (a misspelled name).
    if (before.length && (before.some(find) || before.length <= 3)) {
      for (const w of before) {
        const c = find(w);
        if (c) add(c); else if (!FILLER.has(w)) missing.push(w);
      }
      if (cast.length) text = text.slice(colon + 1);   // no name matched: keep it all, in case it's the story
    } else {                                     // "mira tom find a dog": leading names only
      const parts = text.split(/(\s+|,)/);
      let i = 0;
      for (; i < parts.length; i++) {
        const p = parts[i].trim();
        if (!p || p === ',') continue;
        const c = find(p);
        if (c) add(c); else if (!FILLER.has(p.toLowerCase())) break;
      }
      text = parts.slice(i).join('');
    }
    if (!ok && missing.length) missing.push('(the character list could not be loaded)');
    const snap = cast.map((c) => ({ id: c.id, name: c.name, text: c.text.slice(0, MAX_SHEET) }));
    return { text: text.trim(), cast: snap, missing };
  }

  // Starts the story chat: Storyteller on, the cast copied in. Returns the text to send.
  async function start(text, newChat) {
    const r = await parse(text);
    if (!r) return null;
    applyPreset('story');
    const chat = newChat();
    chat.story = true;
    if (r.cast.length) chat.cast = r.cast;
    if (r.missing.length) chat.castMissing = r.missing;
    const t = [r.cast.map((c) => c.name.split(' ')[0]).join(', '), r.text].filter(Boolean).join(': ') || 'New story';
    chat.title = '📖 ' + (t.length > 42 ? t.slice(0, 42) + '…' : t);
    return r.text;
  }

  function prompt(chat) {
    if (!chat?.cast?.length) return '';
    return `\n\nSTORY CHARACTERS: ${USER_NAME} created these characters. Keep each one exactly as written: ` +
      'their looks, personality, hobbies, way of speaking, history and relationships. Never contradict a sheet ' +
      '(no new scars, different ages or changed backstories). Show their personality through what they do and say. ' +
      'You may add minor new characters when the story needs them.\n\n' +
      chat.cast.map((c) => c.text.trim()).join('\n\n');
  }

  function banner(chat) {
    if (!chat?.story) return null;
    const b = document.createElement('div');
    b.className = 'cast-banner';
    if (chat.cast?.length) {
      const cost = tokens(chat.cast.map((c) => c.text).join('\n'));
      b.textContent = `🎭 Cast: ${chat.cast.map((c) => c.name).join(', ')} (about ${cost} tokens of his memory)`;
    } else {
      b.textContent = '📖 New story: no saved characters.';
    }
    if (chat.castMissing?.length) {
      const w = document.createElement('div');
      w.className = 'cast-missing';
      w.textContent = `No character file for: ${chat.castMissing.join(', ')}. Add one in ⚙ Settings → Characters.`;
      b.appendChild(w);
    }
    return b;
  }

  // ---------- ⚙ Settings → Characters ----------
  function fillPicker(selectId) {
    const keep = selectId ?? pick.value;
    pick.innerHTML = '';
    for (const c of list) pick.add(new Option(c.name, c.id));
    pick.add(new Option('+ New character', ''));
    pick.value = list.some((c) => c.id === keep) ? keep : (list[0]?.id ?? '');
    show();
  }
  function show() {
    const c = list.find((x) => x.id === pick.value);
    box.value = c ? c.text : TEMPLATE;
    delBtn.hidden = !c;
    note.textContent = c ? `characters\\${c.id}.md · about ${tokens(c.text)} tokens` :
      `${list.length} character${list.length === 1 ? '' : 's'} · use them with /story name: …`;
  }
  pick.onchange = show;

  async function call(method, url, body) {
    const r = await fetch(url, { method, headers: { 'Content-Type': 'application/json' }, body: body && JSON.stringify(body) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'Failed');
    return r.json();
  }

  saveBtn.onclick = async () => {
    saveBtn.textContent = 'Saving…';
    try {
      const j = await call('POST', '/api/characters', { id: pick.value || null, text: box.value });
      await load(); fillPicker(j.id);
      saveBtn.textContent = 'Saved ✓';
    } catch (e) { saveBtn.textContent = 'Failed: ' + e.message; }
    setTimeout(() => (saveBtn.textContent = 'Save character'), 1500);
  };

  delBtn.onclick = async () => {
    if (!delBtn.classList.contains('armed')) {
      delBtn.classList.add('armed');
      delBtn.textContent = 'Click again';
      setTimeout(() => { delBtn.classList.remove('armed'); delBtn.textContent = 'Delete'; }, 3000);
      return;
    }
    delBtn.classList.remove('armed');
    delBtn.textContent = 'Delete';
    try { await call('DELETE', '/api/characters/' + encodeURIComponent(pick.value)); } catch { /* list shows what's left */ }
    await load();
  };

  window.Characters = { start, prompt, banner, load };
  load();
})();
