// Memory: lasting facts about you that Cygwah keeps between chats (memory.md on the PC,
// bridge/store.py). He adds one by ending a reply with a ```remember block; it's saved
// right away and shown under the reply with a Forget button. Edit the list in
// ⚙ Settings → Memory. In Coder and Web Dev he's also shown his recent mistakes from
// notebook/mistakes.md (study mode and self-checks), so he doesn't repeat them.
// Loaded after app.js; uses: settings, USER_NAME, renderMessages, currentChat, save.
(function () {
  const BLOCK = /^[ \t]*```remember[ \t]*\n([\s\S]*?)^[ \t]*```[ \t]*$/gim;
  let facts = [], mistakes = [];
  const box = document.getElementById('memoryText');
  const note = document.getElementById('memoryNote');
  const saveBtn = document.getElementById('memorySave');

  async function load() {
    if (location.protocol === 'file:') return;
    try {
      const j = await (await fetch('/api/memory', { cache: 'no-store' })).json();
      facts = j.facts || [];
      box.value = j.text || '';
      note.textContent = `${facts.length} fact${facts.length === 1 ? '' : 's'} · saved in ${j.file}`;
      mistakes = (await (await fetch('/api/notebook/mistakes', { cache: 'no-store' })).json()).items || [];
    } catch { note.textContent = 'Unavailable: the ears server is not running.'; }
  }

  async function post(body) {
    const r = await fetch('/api/memory', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'Failed');
    return r.json();
  }

  saveBtn.onclick = async () => {
    saveBtn.textContent = 'Saving…';
    try { await post({ text: box.value }); await load(); saveBtn.textContent = 'Saved ✓'; }
    catch (e) { saveBtn.textContent = 'Failed: ' + e.message; }
    setTimeout(() => (saveBtn.textContent = 'Save memory'), 1500);
  };

  function prompt(chat) {
    let p = `\n\nMEMORY: lasting facts about ${USER_NAME} from earlier chats` +
      (facts.length ? `:\n${facts.map((f) => '- ' + f).join('\n')}\n` : ': none yet.\n') +
      `When you learn a NEW lasting fact about ${USER_NAME} (their projects, tools, setup or preferences), ` +
      'end your reply with:\n```remember\n<one short line>\n```\n' +
      'Only lasting facts worth knowing in future chats, never passwords or secrets, and not facts already listed.';
    if (chat?.private) {                 // /incognito: use what he knows, learn nothing from it
      p = p.replace(/When you learn a NEW[\s\S]*$/,
        `THIS IS AN INCOGNITO CHAT: ${USER_NAME} started it with /incognito. It isn't saved anywhere (not in the browser, ` +
        'not on the PC, not synced), nothing from it goes into your memory or notebook, and it disappears when the page is ' +
        'refreshed or closed: you will not remember it in later chats. Never write remember blocks here. ' +
        'If asked whether this chat is saved or remembered, say so plainly. You may still use the facts listed above.');
    }
    if (chat?.story && !chat.private) {  // /story: what happens in a story isn't a fact about you
      p = p.replace(/When you learn a NEW[\s\S]*$/,
        `THIS IS A STORY CHAT: the story, its events and its characters are fiction, not facts about ${USER_NAME}. ` +
        'Never write remember blocks here.');
    }
    if (mistakes.length && ['coder', 'webdev'].includes(settings.preset)) {
      p += `\n\nMistakes you made before (don't repeat them):\n${mistakes.map((m) => '- ' + m).join('\n')}`;
    }
    return p;
  }

  const strip = (text) => (text || '').replace(BLOCK, '').trim();

  async function afterReply(chat, msg) {
    if (chat.private || chat.story) return;   // private chat or a story (/story): nothing is remembered
    const found = [...(msg.content || '').matchAll(BLOCK)].map((x) => x[1].trim()).filter(Boolean).slice(0, 3);
    if (!found.length || location.protocol === 'file:') return;
    msg.remembered = [];
    for (const f of found) {
      try { if ((await post({ remember: f })).added) msg.remembered.push(f); } catch { /* shown as nothing saved */ }
    }
    save();
    await load();
    if (msg.remembered.length && currentChat() === chat) renderMessages();
  }

  function noteEl(m) {
    const el = document.createElement('div');
    el.className = 'mem-note';
    for (const f of m.remembered) {
      const row = document.createElement('div');
      row.innerHTML = '🧠 Remembered: <span></span> ';
      row.querySelector('span').textContent = f;
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = 'Forget';
      b.onclick = async () => {
        await post({ forget: f }).catch(() => {});
        m.remembered = m.remembered.filter((x) => x !== f);
        save(); await load(); renderMessages();
      };
      row.appendChild(b);
      el.appendChild(row);
    }
    return el;
  }

  window.Memory = { prompt, strip, afterReply, noteEl, load };
  load();
})();
