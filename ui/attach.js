// Attachments for Cygwah: documents, images and audio.
// - Text and code files are read here in the browser.
// - PDF / DOCX / PPTX go to the bridge (bridge/files.py) to be turned into text.
// - Audio and video files go to the bridge to be transcribed by Whisper.
// - Images are shrunk here and sent to the model, if the loaded model can see.
// Everything has to fit Cygwah's memory (4096 tokens), so long files are cut short.
// Loaded after app.js; uses its globals: els, settings, ctxLimit, modelVision, checkServer,
// autosize, updateSendState.
(function () {
  const TEXT_EXT = /\.(txt|md|markdown|csv|tsv|json|jsonl|js|mjs|cjs|ts|tsx|jsx|py|gd|gdshader|tscn|tres|godot|cfg|ini|toml|ya?ml|xml|html?|css|scss|c|h|cpp|hpp|cs|java|kt|rs|go|rb|php|lua|sh|bat|ps1|sql|log|srt|vtt)$/i;
  const AUDIO_EXT = /\.(mp3|wav|m4a|ogg|oga|opus|flac|aac|wma|webm|mp4|mkv|mov|avi)$/i;
  const IMG_MAX = 1024;      // longest side sent to the model (KoboldCpp's default limit)
  const ICON = {
    doc: '<svg viewBox="0 0 24 24"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/></svg>',
    audio: '<svg viewBox="0 0 24 24"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>',
    x: '<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>',
  };
  const hasBridge = location.protocol !== 'file:';

  const tray = document.getElementById('attachTray');
  const picker = document.getElementById('fileInput');
  let items = [];

  // Rough and on the safe side: a 1024x576 image measured ~170 tokens in KoboldCpp.
  const imgTokens = (w, h) => Math.ceil((Math.ceil(w / 32) * Math.ceil(h / 32)) / 2) + 12;
  // Room left for file text: the whole memory minus the reply, the instructions and a little chat.
  const memoryTokens = () => ctxLimit - settings.maxTokens - 700;

  function kindOf(f) {
    if (f.type.startsWith('image/')) return 'image';
    if (f.type.startsWith('audio/') || f.type.startsWith('video/') || AUDIO_EXT.test(f.name)) return 'audio';
    return 'doc';
  }

  async function add(file) {
    const it = { id: Math.random().toString(36).slice(2), kind: kindOf(file), name: file.name || 'pasted image.png', status: 'working' };
    items.push(it);
    renderTray();
    try {
      if (it.kind === 'image') await readImage(file, it);
      else await readText(file, it);
      it.status = 'ready';
    } catch (e) {
      it.status = 'error';
      it.error = e.message;
    }
    renderTray();
  }

  async function readImage(file, it) {
    await checkServer();
    if (!modelVision) throw new Error("This model can't see images. Use the vision model (see start.bat).");
    const bmp = await createImageBitmap(file);
    // Small images are enlarged (up to 2x): in testing, text in a 640 px image was
    // misread and the same image at 1024 px was read exactly.
    const scale = Math.min(2, IMG_MAX / Math.max(bmp.width, bmp.height));
    it.w = Math.round(bmp.width * scale);
    it.h = Math.round(bmp.height * scale);
    it.dataUrl = toJpeg(bmp, it.w, it.h, 0.85);
    const t = Math.min(1, 200 / Math.max(it.w, it.h));
    it.thumb = toJpeg(bmp, Math.round(it.w * t), Math.round(it.h * t), 0.75);
    it.tokens = imgTokens(it.w, it.h);
    const used = items.filter((x) => x !== it && x.status === 'ready').reduce((s, x) => s + cost(x), 0);
    if (used + it.tokens > memoryTokens()) throw new Error("Not enough memory left for this image. Send it on its own.");
    it.info = `${it.w}×${it.h}`;
  }

  function toJpeg(bmp, w, h, q) {
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    const g = c.getContext('2d');
    g.fillStyle = '#fff';                       // transparent PNGs would turn black
    g.fillRect(0, 0, w, h);
    g.drawImage(bmp, 0, 0, w, h);
    return c.toDataURL('image/jpeg', q);
  }

  async function readText(file, it) {
    let text;
    if (it.kind === 'doc' && (TEXT_EXT.test(file.name) || file.type.startsWith('text/'))) {
      text = await file.text();
    } else {
      if (!hasBridge) throw new Error('Open Cygwah through start.bat to read this kind of file.');
      const url = (it.kind === 'audio' ? '/api/files/transcribe' : '/api/files/text') + '?name=' + encodeURIComponent(file.name);
      const res = await fetch(url, { method: 'POST', body: file });
      const j = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(j.detail || `Failed (${res.status})`);
      text = j.text;
      if (it.kind === 'audio') {
        if (!text) throw new Error('No speech found in this recording.');
        const d = Math.round(j.duration);
        it.info = `${Math.floor(d / 60)}:${String(d % 60).padStart(2, '0')} transcribed`;
      }
    }
    text = (text || '').trim();
    if (!text) throw new Error('This file is empty.');
    const used = items.filter((x) => x !== it && x.status === 'ready').reduce((s, x) => s + cost(x), 0);
    const room = Math.floor((memoryTokens() - used) * 3.2);
    if (room < 400) throw new Error("Not enough memory left. Send this file on its own.");
    it.truncated = text.length > room;
    it.text = it.truncated ? text.slice(0, room) : text;
    const pct = Math.round((it.text.length / text.length) * 100);
    const words = it.text.split(/\s+/).length;
    it.info = (it.info ? it.info + ' · ' : '') + (it.truncated ? `first ${pct}% fits (~${words} words)` : `~${words} words`);
  }

  const cost = (x) => (x.kind === 'image' ? x.tokens || 800 : Math.ceil((x.text || '').length / 3.2) + 20);

  // ---------- Tray (attachments waiting to be sent) ----------
  function chip(a, onRemove) {
    const el = document.createElement('div');
    el.className = `chip ${a.kind} ${a.status || 'ready'}`;
    const vis = a.thumb ? `<img src="${a.thumb}" alt="">` : `<span class="chip-icon">${a.kind === 'image' ? ICON.doc : ICON[a.kind]}</span>`;
    el.innerHTML = `${vis}<span class="chip-text"><b></b><small></small></span>`;
    el.querySelector('b').textContent = a.name;
    el.querySelector('small').textContent =
      a.status === 'working' ? (a.kind === 'audio' ? 'Transcribing…' : a.kind === 'image' ? 'Preparing…' : 'Reading…')
        : a.status === 'error' ? a.error : a.info || '';
    if (a.truncated) el.classList.add('cut');
    if (onRemove) {
      const x = document.createElement('button');
      x.type = 'button';
      x.className = 'chip-x';
      x.title = 'Remove';
      x.innerHTML = ICON.x;
      x.onclick = (e) => { e.stopPropagation(); onRemove(); };
      el.appendChild(x);
    }
    if (a.status !== 'working' && a.status !== 'error') el.onclick = () => preview(a);
    return el;
  }

  function renderTray() {
    tray.innerHTML = '';
    tray.hidden = !items.length;
    for (const it of items) tray.appendChild(chip(it, () => { items = items.filter((x) => x !== it); renderTray(); }));
    updateSendState();
  }

  // ---------- Preview (click a chip or a sent image) ----------
  function preview(a) {
    const box = document.createElement('div');
    box.className = 'lightbox';
    if (a.kind === 'image') {
      const img = document.createElement('img');
      img.src = a.dataUrl || a.thumb;
      box.appendChild(img);
    } else {
      const card = document.createElement('div');
      card.className = 'lightbox-text';
      card.innerHTML = '<h3></h3><pre></pre>';
      card.querySelector('h3').textContent = a.name + (a.truncated ? ' (only the first part was sent)' : '');
      card.querySelector('pre').textContent = a.text;
      card.onclick = (e) => e.stopPropagation();
      box.appendChild(card);
    }
    box.onclick = () => box.remove();
    document.body.appendChild(box);
  }

  // ---------- What a message sends to the model ----------
  function forApi(m, est) {
    const atts = m.attachments || [];
    let text = m.content || '';
    const files = atts.filter((a) => a.kind !== 'image');
    const imgs = atts.filter((a) => a.kind === 'image');
    if (files.length) {
      const blocks = files.map((a) =>
        `[${a.kind === 'audio' ? 'Transcript of the audio file' : 'Attached file'}: ${a.name}` +
        `${a.truncated ? ' (cut short, only the beginning fits)' : ''}]\n${a.text}\n[End of ${a.name}]`);
      const ask = text || (files.length > 1 ? 'Summarize these files.' : files[0].kind === 'audio'
        ? 'Summarize what is said in this recording.' : 'Summarize this file.');
      text = blocks.join('\n\n') + '\n\n' + ask;
    }
    if (!imgs.length) return { content: text, cost: est(text) };
    if (!text) text = imgs.length > 1 ? 'Describe these images.' : 'Describe this image.';
    if (!modelVision) {
      text += `\n\n[The user attached ${imgs.length} image(s), but the current model can't see images.]`;
      return { content: text, cost: est(text) };
    }
    const parts = [{ type: 'text', text }];
    let total = est(text);
    for (const a of imgs) {
      if (!a.dataUrl) { parts[0].text += `\n[The image "${a.name}" is no longer stored.]`; continue; }
      parts.push({ type: 'image_url', image_url: { url: a.dataUrl } });
      total += a.tokens || 800;
    }
    return { content: parts, cost: total };
  }

  function renderSent(atts) {
    const wrap = document.createElement('div');
    wrap.className = 'sent-atts';
    for (const a of atts) {
      if (a.kind === 'image') {
        const img = document.createElement('img');
        img.className = 'sent-img';
        img.src = a.thumb || a.dataUrl;
        img.title = a.name;
        img.onclick = () => preview(a);
        wrap.appendChild(img);
      } else {
        wrap.appendChild(chip(a));
      }
    }
    return wrap;
  }

  // ---------- Ways in: button, drag and drop, paste ----------
  document.getElementById('attachBtn').onclick = () => !busy && picker.click();
  picker.onchange = () => { [...picker.files].forEach(add); picker.value = ''; };

  let drag = 0;
  const overlay = document.createElement('div');
  overlay.className = 'drop-overlay';
  overlay.innerHTML = '<div>Drop documents, images or audio for Cygwah</div>';
  document.body.appendChild(overlay);
  const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes('Files');
  document.addEventListener('dragenter', (e) => { if (hasFiles(e)) { drag++; overlay.classList.add('on'); } });
  document.addEventListener('dragleave', (e) => { if (hasFiles(e) && --drag <= 0) { drag = 0; overlay.classList.remove('on'); } });
  document.addEventListener('dragover', (e) => { if (hasFiles(e)) e.preventDefault(); });
  document.addEventListener('drop', (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    drag = 0;
    overlay.classList.remove('on');
    [...e.dataTransfer.files].forEach(add);
  });
  els.input.addEventListener('paste', (e) => {
    const files = [...(e.clipboardData?.files || [])];
    if (files.length) { e.preventDefault(); files.forEach(add); }
  });

  window.Attach = {
    pending: () => items.some((x) => x.status === 'working'),
    count: () => items.filter((x) => x.status === 'ready').length,
    take() {
      const ready = items.filter((x) => x.status === 'ready').map(({ id, status, error, ...keep }) => keep);
      items = [];
      renderTray();
      return ready;
    },
    forApi,
    renderSent,
  };
  updateSendState();
})();
