// Chats on the PC: every chat is also saved as chats/<id>.json by the ears server
// (bridge/store.py), so the PC and your phone see the same chats and clearing the browser
// loses nothing. The browser keeps a copy for speed; this file keeps the two in step:
//   - on start, and every 20 s: newer chats from the PC come in, deleted ones go away
//   - after every change: changed chats are uploaded (a second later, in one go)
// A deleted chat isn't lost: it moves to chats/deleted/ on the PC.
// Loaded after app.js; wraps its save(), and uses: chats, currentId, busy, renderAll.
(function () {
  if (location.protocol === 'file:') return;          // no ears server: browser only
  const sent = new Map();                              // chat id -> fingerprint last uploaded
  let timer = null, ready = false;

  // Cheap fingerprint: length + a rolling hash of the JSON.
  const print = (c) => { const s = JSON.stringify(c); let h = 0; for (let i = 0; i < s.length; i += 7) h = (h * 31 + s.charCodeAt(i)) | 0; return s.length + ':' + h; };

  const baseSave = save;
  save = function () {                                  // app.js and the other files call save()
    baseSave();
    if (ready) { clearTimeout(timer); timer = setTimeout(upload, 1200); }
  };

  async function upload() {
    const ids = new Set(chats.map((c) => c.id));
    for (const c of chats) {
      if (!c.messages.length || c.private) continue;  // empty or incognito chats stay off the PC
      const fp = print(c);
      if (sent.get(c.id) === fp) continue;
      try {
        const r = await fetch('/api/chats/' + encodeURIComponent(c.id), {
          method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(c),
        });
        if (r.ok) sent.set(c.id, fp);
      } catch { return; }                              // offline: try again on the next change
    }
    for (const id of [...sent.keys()]) {
      if (ids.has(id)) continue;
      try { await fetch('/api/chats/' + encodeURIComponent(id), { method: 'DELETE' }); sent.delete(id); } catch { return; }
    }
  }

  async function pull() {
    let list;
    try { list = await (await fetch('/api/chats', { cache: 'no-store' })).json(); } catch { return false; }
    let changed = false;
    const deleted = new Set(list.deleted || []);
    const before = chats.length;
    chats = chats.filter((c) => !deleted.has(c.id) || (busy && c.id === currentId));
    if (chats.length !== before) changed = true;
    for (const s of list.chats || []) {
      const local = chats.find((c) => c.id === s.id);
      if (local && (local.updated || 0) >= s.updated) { if (!sent.has(s.id)) sent.set(s.id, print(local)); continue; }
      if (busy && local && local.id === currentId) continue;          // don't swap a chat mid-reply
      try {
        const full = await (await fetch('/api/chats/' + encodeURIComponent(s.id))).json();
        if (local) Object.assign(local, full); else chats.push(full);
        sent.set(s.id, print(full));
        changed = true;
      } catch { /* try next time */ }
    }
    if (currentId && !chats.some((c) => c.id === currentId)) currentId = chats[0]?.id ?? null;
    return changed;
  }

  document.addEventListener('DOMContentLoaded', async () => {
    if (await pull()) { baseSave(); renderAll(); }
    ready = true;
    upload();                                          // chats that only this browser had
    setInterval(async () => {
      if (document.hidden || busy) return;
      if (await pull()) { baseSave(); renderAll(); }
    }, 20000);
  });
})();
