// Chat tools in the sidebar: rename a chat (✏ or double-click its title) and export it
// as Markdown (readable) or JSON (complete, images included).
// Loaded after app.js; uses its globals: chats, save, renderSidebar, AI_NAME.
(function () {
  const ICON = {
    edit: '<svg viewBox="0 0 24 24"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>',
    download: '<svg viewBox="0 0 24 24"><path d="M12 3v12M7 10l5 5 5-5M5 21h14"/></svg>',
  };

  function iconButton(title, svg, onClick) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'item-btn';
    b.title = title;
    b.innerHTML = svg;
    b.onclick = (e) => { e.stopPropagation(); onClick(e); };
    return b;
  }

  function buttons(chat, titleEl) {
    titleEl.ondblclick = (e) => { e.stopPropagation(); rename(chat, titleEl); };
    return [
      iconButton('Rename', ICON.edit, () => rename(chat, titleEl)),
      iconButton('Export', ICON.download, (e) => exportMenu(chat, e.currentTarget)),
    ];
  }

  // ---------- Rename ----------
  function rename(chat, titleEl) {
    const input = document.createElement('input');
    input.className = 'rename-input';
    input.value = chat.title;
    input.maxLength = 80;
    input.setAttribute('aria-label', 'Chat title');
    titleEl.replaceWith(input);
    input.focus();
    input.select();
    let done = false;
    const finish = (keep) => {
      if (done) return;
      done = true;
      const v = input.value.trim();
      if (keep && v && v !== chat.title) { chat.title = v; save(); }
      renderSidebar();
    };
    input.onkeydown = (e) => {
      e.stopPropagation();
      if (e.key === 'Enter') finish(true);
      else if (e.key === 'Escape') finish(false);
    };
    input.onblur = () => finish(true);
    input.onclick = (e) => e.stopPropagation();
  }

  // ---------- Export ----------
  let menu = null;
  function closeMenu() { menu?.remove(); menu = null; }
  document.addEventListener('click', closeMenu);
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeMenu(); });

  function exportMenu(chat, anchor) {
    closeMenu();
    menu = document.createElement('div');
    menu.className = 'popover';
    const opts = [
      ['Markdown (.md)', 'Readable: for notes, sharing or printing', () => download(chat, 'md')],
      ['JSON (.json)', 'Complete copy, images and files included', () => download(chat, 'json')],
    ];
    for (const [label, hint, go] of opts) {
      const b = document.createElement('button');
      b.type = 'button';
      b.innerHTML = '<b></b><small></small>';
      b.querySelector('b').textContent = label;
      b.querySelector('small').textContent = hint;
      b.onclick = (e) => { e.stopPropagation(); closeMenu(); go(); };
      menu.appendChild(b);
    }
    menu.onclick = (e) => e.stopPropagation();
    document.body.appendChild(menu);
    const r = anchor.getBoundingClientRect();
    menu.style.left = Math.min(r.left, innerWidth - menu.offsetWidth - 8) + 'px';
    menu.style.top = Math.min(r.bottom + 6, innerHeight - menu.offsetHeight - 8) + 'px';
  }

  function toMarkdown(chat) {
    const when = new Date(chat.updated || Date.now()).toLocaleString();
    const out = [`# ${chat.title}`, '', `_Exported from ${AI_NAME} · ${when}_`, ''];
    for (const m of chat.messages) {
      out.push('---', '', m.role === 'user' ? '### You' : `### ${AI_NAME}`, '');
      if (m.attachments?.length) {
        out.push('📎 ' + m.attachments.map((a) =>
          `${a.name} (${a.kind}${a.info ? ', ' + a.info : ''})`).join(' · '), '');
      }
      if (m.error) out.push(`_(Error: ${m.error})_`, '');
      else if (m.content) out.push(m.content, '');
      if (m.sources?.length) {
        out.push('📚 Sources: ' + m.sources.map((s) => `[${s.source}: ${s.title}](${s.ref})`).join(' · '), '');
      }
    }
    return out.join('\n');
  }

  function download(chat, kind) {
    const text = kind === 'md'
      ? toMarkdown(chat)
      : JSON.stringify({ app: AI_NAME, exported: new Date().toISOString(), chat }, null, 2);
    const slug = chat.title.toLowerCase().replace(/[^\w]+/g, '-').replace(/^-|-$/g, '').slice(0, 50) || 'chat';
    const day = new Date().toISOString().slice(0, 10);
    const blob = new Blob([text], { type: kind === 'md' ? 'text/markdown' : 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `cygwah-${slug}-${day}.${kind}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  window.ChatTools = { buttons, rename, toMarkdown };
})();
