// Model switch: click the model name at the top to swap between the everyday and the
// coding model, without closing anything. KoboldCpp runs in admin mode with the settings
// files in profiles/ (start.bat); switching takes ~15 s (everyday) to ~60 s (coder), and
// the dot turns green again when it's ready. Only on the PC itself.
// Loaded after app.js; uses: API, ON_PC, busy, els, checkServer.
(function () {
  const PROFILES = {
    'everyday.kcpps': { name: '👁 Everyday', hint: 'Qwen3-VL 4B · sees images · fast · unfiltered', match: /VL/i },
    'coder.kcpps': { name: '💻 Coder', hint: 'Qwen3-Coder 30B · much better code · needs ~16 GB free RAM', match: /Coder/i },
  };
  if (/Mac/.test(navigator.platform)) {      // start-mac.sh: the settings files in profiles/mac/
    Object.assign(PROFILES['coder.kcpps'], { hint: 'Qwen3.5 9B · better code · no images', match: /Qwen3\.5-9B/i });
  }
  if (!ON_PC || location.protocol === 'file:') return;
  let menu = null;

  els.status.style.cursor = 'pointer';
  els.status.title = 'Click to switch models';
  els.status.addEventListener('click', async (e) => {
    e.stopPropagation();
    if (menu) return close();
    let options = [];
    try { options = await (await fetch(API + '/api/admin/list_options')).json(); } catch { /* not running */ }
    const files = options.filter((o) => o.endsWith('.kcpps'));
    menu = document.createElement('div');
    menu.className = 'popover';
    const current = els.statusText.textContent;
    if (!files.length) {
      menu.innerHTML = '<div class="pop-note">Model switching needs Cygwah started with start.bat or start-mac.sh (and the model loaded).</div>';
    }
    for (const f of files) {
      const p = PROFILES[f] || { name: f.replace('.kcpps', ''), hint: '' };
      const b = document.createElement('button');
      b.type = 'button';
      const on = p.match?.test(current);
      b.innerHTML = '<b></b><small></small>';
      b.querySelector('b').textContent = p.name + (on ? '  ✓ loaded' : '');
      b.querySelector('small').textContent = p.hint;
      b.disabled = on || busy;
      b.onclick = () => { close(); switchTo(f, p.name); };
      menu.appendChild(b);
    }
    document.body.appendChild(menu);
    const r = els.status.getBoundingClientRect();
    menu.style.left = r.left + 'px';
    menu.style.top = r.bottom + 6 + 'px';
  });
  document.addEventListener('click', () => close());
  function close() { menu?.remove(); menu = null; }

  async function switchTo(file, name) {
    if (busy) return;
    els.status.className = 'status';
    els.statusText.textContent = `Switching to ${name}…`;
    try {
      const r = await fetch(API + '/api/admin/reload_config', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ filename: file }),
      });
      if (!r.ok) throw new Error(`${r.status}`);
    } catch (e) {
      els.statusText.textContent = `Couldn't switch (${e.message})`;
      return;
    }
    // KoboldCpp restarts with the new model; check until it answers, then show it.
    const t0 = Date.now();
    await new Promise((res) => setTimeout(res, 4000));
    while (Date.now() - t0 < 240000) {
      if (await checkServer() && PROFILES[file]?.match.test(els.status.title)) break;   // title = loaded model
      els.status.className = 'status';
      els.statusText.textContent = `Switching to ${name}… ${Math.round((Date.now() - t0) / 1000)} s`;
      await new Promise((res) => setTimeout(res, 2500));
    }
    els.status.title = 'Click to switch models';
  }
})();
