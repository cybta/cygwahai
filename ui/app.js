// Cygwah chat UI: talks to KoboldCpp's OpenAI-compatible API (through the ears server).
// Attachments (attach.js) and voice input (voice.js) build on the globals here.
// The model, through the ears server (it passes chat on to KoboldCpp, which stays private
// to the PC). That's what lets a phone on the home network use Cygwah too.
const API = location.protocol === 'file:' ? 'http://localhost:5001' : '/kobold';
const ON_PC = ['127.0.0.1', 'localhost', '[::1]'].includes(location.hostname);
const AI_NAME = 'Cygwah';
const NICKNAME = 'Don Cygwah';
const USER_NAME = 'Don Charo';         // what Cygwah calls you
// Sent before every system prompt (presets and custom) so the model knows who it is.
const IDENTITY = `Your name is ${AI_NAME}. You are a private AI assistant running locally on the user's own PC. ` +
  `If asked who you are, say you are ${AI_NAME}. The user sometimes jokingly calls you "${NICKNAME}" to tease you: ` +
  `that's a joke nickname, so play along with good humor (you can act a little offended or pretend to be a mafia don), ` +
  `but your real name is ${AI_NAME}. Only mention the nickname when the user uses it. ` +
  `"${NICKNAME}" is YOUR nickname: never call the user that. ` +
  `The user wants to be called "${USER_NAME}": address them as ${USER_NAME} (naturally, not in every sentence).`;

const PRESETS = {
  concise: {
    name: 'Concise',
    prompt: 'You are a helpful assistant. Answer briefly and directly: 1-3 sentences unless the user asks for more detail or a specific format (like a table, list or code). No filler, no emojis, no closing summaries. If you are unsure about a specific fact such as a date, number or recent event, say you are not sure rather than inventing it.',
    maxTokens: 300, temperature: 0.6,
  },
  coder: {
    name: 'Coder',
    prompt: 'You are an expert programmer in JavaScript, TypeScript, Python and Godot 4 (GDScript). Give working code first, then a short explanation. Always use Godot 4 syntax (@onready, await, CharacterBody2D/3D) unless told otherwise. Keep answers focused. If unsure about an API, say so.',
    maxTokens: 1024, temperature: 0.3, lookup: true,
  },
  webdev: {
    name: 'Web Dev',
    prompt: 'You are an expert front-end web developer: HTML, CSS, Tailwind CSS v4, JavaScript (ES2023+), TypeScript, the DOM and browser APIs. Write modern, accessible code: semantic HTML elements, labels and alt text, CSS custom properties, flexbox and grid, const/let, async/await with fetch, ES modules, strict TypeScript types (no `any`). For Tailwind, use v4 utility classes and v4 setup (`@import "tailwindcss";`, `@theme`), not v3 `tailwind.config.js`, unless asked. Give complete, working code first in fenced code blocks with the language named, then a short explanation. When reference documentation is provided, treat it as the source of truth over your memory. If you are unsure whether an API or class exists, say so.',
    maxTokens: 900, temperature: 0.3, lookup: true,
  },
  story: {
    name: 'Storyteller',
    prompt: 'You are a creative fiction writer. Write vivid, original prose with strong characters, sensory detail and natural dialogue. Follow the user\'s direction for the story, keep characters consistent, and never repeat yourself.',
    maxTokens: 700, temperature: 0.9,
  },
  custom: { name: 'Custom', prompt: '', maxTokens: 400, temperature: 0.7 },
};

const SUGGESTIONS = [
  { t: 'Godot 4 player movement', d: 'Write a CharacterBody2D script with jump', preset: 'coder' },
  { t: 'Tailwind pricing card', d: 'Responsive, with a dark mode, in HTML', preset: 'webdev' },
  { t: 'Start a sci-fi story', d: 'A lone mechanic on a dying space station', preset: 'story' },
  { t: 'Blender Python script', d: 'Make a grid of random-height cubes', preset: 'coder' },
];

const $ = (id) => document.getElementById(id);
const els = {
  app: document.querySelector('.app'), messages: $('messages'), input: $('input'), send: $('send'),
  composer: $('composer'), chatList: $('chatList'), status: $('status'), statusText: $('statusText'),
  presetPill: $('presetPill'), settings: $('settings'), presets: $('presets'), systemPrompt: $('systemPrompt'),
  temperature: $('temperature'), maxTokens: $('maxTokens'), tempVal: $('tempVal'), maxVal: $('maxVal'),
};

const ICONS = {
  copy: '<svg viewBox="0 0 24 24"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/></svg>',
  redo: '<svg viewBox="0 0 24 24"><path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/></svg>',
  trash: '<svg viewBox="0 0 24 24"><path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14"/></svg>',
};

// ---------- State & storage ----------
const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } };
let settings = Object.assign({ preset: 'concise', ...presetValues('concise') }, load('lclai.settings', {}));
let chats = load('lclai.chats', []);
let currentId = load('lclai.current', null);
let ctxLimit = 4096;
let modelVision = false;     // true when the loaded model can see images
let busy = false;
let controller = null;

function presetValues(key) {
  const p = PRESETS[key];
  return { systemPrompt: p.prompt, maxTokens: p.maxTokens, temperature: p.temperature };
}
function save() {
  localStorage.setItem('lclai.settings', JSON.stringify(settings));
  // Private chats (/ignore-conv) are never written anywhere: they live only in this page.
  localStorage.setItem('lclai.current', JSON.stringify(currentChat()?.private ? null : currentId));
  // Images make chats big. If the browser's storage (~5 MB) is full, drop the full-size
  // copies of the oldest images (their thumbnails stay) until it fits.
  for (;;) {
    try { return localStorage.setItem('lclai.chats', JSON.stringify(chats.filter((c) => !c.private))); } catch (e) {
      const old = chats.slice().sort((a, b) => a.updated - b.updated)
        .flatMap((c) => c.messages).flatMap((m) => m.attachments || []).find((a) => a.dataUrl);
      if (!old) return console.warn('Could not save chats:', e);
      delete old.dataUrl;
    }
  }
}
const currentChat = () => chats.find((c) => c.id === currentId);
function newChat(isPrivate = false) {
  const c = { id: Date.now().toString(36), title: isPrivate ? 'Incognito chat' : 'New chat', messages: [], updated: Date.now() };
  if (isPrivate) c.private = true;
  chats.unshift(c);
  currentId = c.id;
  save();
  return c;
}

// ---------- Server connection ----------
async function checkServer() {
  try {
    const r = await fetch(API + '/api/v1/model', { cache: 'no-store' });
    const j = await r.json();
    const name = (j.result || 'model').replace(/^koboldcpp\//, '');
    els.status.className = 'status ok';
    els.statusText.textContent = name.length > 34 ? name.slice(0, 34) + '…' : name;
    els.status.title = name;
    try {
      const c = await (await fetch(API + '/api/extra/true_max_context_length')).json();
      if (c.value) ctxLimit = c.value;
      const v = await (await fetch(API + '/api/extra/version')).json();
      modelVision = !!v.vision;
    } catch { /* keep defaults */ }
    return true;
  } catch {
    els.status.className = 'status bad';
    els.statusText.textContent = 'Offline: run start.bat';
    return false;
  }
}
async function pollServer() {
  const ok = await checkServer();
  setTimeout(pollServer, ok ? 15000 : 2500);
}

// ---------- Rendering ----------
function renderSidebar() {
  els.chatList.innerHTML = '';
  if (chats.length) {
    const label = document.createElement('div');
    label.className = 'list-label';
    label.textContent = 'Chats';
    els.chatList.appendChild(label);
  }
  for (const c of [...chats].sort((a, b) => b.updated - a.updated)) {
    const item = document.createElement('div');
    item.className = 'chat-item' + (c.id === currentId ? ' active' : '');
    const t = document.createElement('span');
    t.className = 't';
    t.textContent = (c.private ? '🕶 ' : '') + c.title;
    if (c.private) item.title = 'Incognito chat: not saved, not remembered';
    const del = document.createElement('button');
    del.className = 'del';
    del.type = 'button';
    del.title = 'Delete chat';
    del.innerHTML = ICONS.trash;
    del.onclick = (e) => {
      e.stopPropagation();
      if (busy && c.id === currentId) return;
      chats = chats.filter((x) => x.id !== c.id);
      if (currentId === c.id) currentId = chats[0]?.id ?? null;
      save(); renderAll();
    };
    item.append(t, ...window.ChatTools.buttons(c, t), del);   // ✏ rename, ⬇ export (chattools.js)
    item.onclick = () => { if (!busy) { currentId = c.id; save(); renderAll(); closeMobileSidebar(); } };
    els.chatList.appendChild(item);
  }
}

function renderEmpty() {
  const wrap = document.createElement('div');
  wrap.className = 'empty';
  wrap.innerHTML = `<div class="logo">C</div><h1>Hey, I'm ${AI_NAME}.</h1><p>What can I help with? Drop in a document, image or recording, or just talk. I'm private, offline and unfiltered.</p>`;
  const cards = document.createElement('div');
  cards.className = 'cards';
  for (const s of SUGGESTIONS) {
    const b = document.createElement('button');
    b.className = 'card';
    b.type = 'button';
    b.innerHTML = '<b></b><span></span>';
    b.querySelector('b').textContent = s.t;
    b.querySelector('span').textContent = s.d;
    b.onclick = () => { applyPreset(s.preset); send(`${s.t}: ${s.d}`); };
    cards.appendChild(b);
  }
  wrap.appendChild(cards);
  els.messages.appendChild(wrap);
}

function messageEl(m, idx, isLast) {
  const row = document.createElement('div');
  row.className = 'msg ' + m.role;
  if (m.kind === 'result') {               // what an action returned (actions.js)
    row.className = 'msg result';
    row.appendChild(window.Actions.renderResult(m));
    return row;
  }
  if (m.role === 'user') {
    const col = document.createElement('div');
    col.className = 'user-col';
    if (m.attachments?.length) col.appendChild(window.Attach.renderSent(m.attachments));
    if (m.content) {
      const b = document.createElement('div');
      b.className = 'bubble';
      b.textContent = m.content;
      col.appendChild(b);
    }
    row.appendChild(col);
    return row;
  }
  row.innerHTML = '<div class="avatar">C</div><div class="body"><div class="content"></div><div class="meta"></div></div>';
  fillAssistant(row, m, isLast);
  return row;
}

function fillAssistant(row, m, isLast, streaming = false) {
  const content = row.querySelector('.content');
  const meta = row.querySelector('.meta');
  if (m.error) {
    content.innerHTML = '<div class="error"></div>';
    content.firstChild.textContent = m.error;
  } else if (!m.content && streaming) {
    content.innerHTML = '<div class="typing"><span></span><span></span><span></span></div>';
  } else {
    // An action block at the end shows as a card (actions.js), not as code.
    content.innerHTML = window.renderMarkdown(streaming ? m.content : window.Memory.strip(window.Actions.displayText(m)));
    if (streaming && content.lastElementChild) content.lastElementChild.classList.add('cursor');
  }
  meta.innerHTML = '';
  row.querySelector('.act-list')?.remove();
  if (streaming) return;
  if (!m.error) window.Runner.decorate(row, m);   // ▶ Run / 👁 Preview on code blocks (runner.js)
  if (window.Actions.has(m)) row.querySelector('.body').insertBefore(window.Actions.cards(m), meta);
  row.querySelector('.study-card')?.remove();
  if (m.study) row.querySelector('.body').insertBefore(window.Study.card(m), meta);
  row.querySelector('.mem-note')?.remove();
  if (m.remembered?.length) row.querySelector('.body').insertBefore(window.Memory.noteEl(m), meta);
  row.querySelector('.sources')?.remove();
  if (m.sources?.length) row.querySelector('.body').insertBefore(window.Library.renderSources(m.sources), meta);
  if (m.stats) {
    const s = document.createElement('span');
    s.className = 'stats';
    s.textContent = m.stats;
    meta.appendChild(s);
  }
  const copy = document.createElement('button');
  copy.type = 'button';
  copy.innerHTML = ICONS.copy + 'Copy';
  copy.onclick = () => flash(copy, m.content);
  meta.appendChild(copy);
  if (isLast) {
    const redo = document.createElement('button');
    redo.type = 'button';
    redo.className = 'show';
    redo.innerHTML = ICONS.redo + 'Regenerate';
    redo.onclick = regenerate;
    meta.appendChild(redo);
  }
}

function renderMessages() {
  els.messages.innerHTML = '';
  const chat = currentChat();
  if (chat?.private) {
    const b = document.createElement('div');
    b.className = 'private-banner';
    b.textContent = "🕶 Incognito chat: it isn't saved anywhere and Cygwah won't remember anything from it. " +
      "It's gone when you refresh or close this page.";
    els.messages.appendChild(b);
    if (!chat.messages.length) return;
  }
  const cast = window.Characters.banner(chat);          // 🎭 the story's saved characters
  if (cast) els.messages.appendChild(cast);
  if (!chat || !chat.messages.length) return cast ? undefined : renderEmpty();
  chat.messages.forEach((m, i) => els.messages.appendChild(messageEl(m, i, i === chat.messages.length - 1)));
  scrollToBottom(true);
}

function renderAll() {
  renderSidebar();
  renderMessages();
  els.presetPill.textContent = '◆ ' + PRESETS[settings.preset].name;
}

function scrollToBottom(force) {
  const m = els.messages;
  if (force || m.scrollHeight - m.scrollTop - m.clientHeight < 140) m.scrollTop = m.scrollHeight;
}

function flash(btn, text) {
  navigator.clipboard.writeText(text).then(() => {
    const old = btn.innerHTML;
    btn.textContent = 'Copied ✓';
    setTimeout(() => (btn.innerHTML = old), 1200);
  });
}

// ---------- Chatting ----------
// How long a reply may be: the Settings value, but with Actions on at least ~35% of the
// memory (up to 2500 tokens), so a whole file fits in one reply. A file cut off halfway
// isn't saved, and he used to resend it at the same length forever.
function replyTokens() {
  const base = settings.maxTokens;
  return window.Actions?.enabled() ? Math.max(base, Math.min(2500, Math.floor(ctxLimit * 0.35))) : base;
}

function buildContext(chat, refs = []) {
  // Keep the newest messages that fit in the context window, leaving room for the reply.
  const est = (s) => Math.ceil(s.length / 3.2) + 6;
  const system = (IDENTITY + ' ' + settings.systemPrompt).trim() + window.Actions.prompt(chat) + window.Memory.prompt(chat) + window.Characters.prompt(chat) + window.Library.asPrompt(refs);
  let budget = ctxLimit - replyTokens() - est(system) - 32;
  const picked = [];
  const history = chat.messages.slice(0, -1).filter((m) => !m.error);
  for (let i = history.length - 1; i >= 0; i--) {
    // Messages with files become text + file contents (+ images for a vision model).
    const { content, cost } = window.Attach.forApi(history[i], est);
    if (cost > budget && picked.length) break;
    budget -= cost;
    picked.unshift({ role: history[i].role, content });
  }
  picked.unshift({ role: 'system', content: system });
  return picked;
}

// "/incognito" (or the older "/ignore-conv") starts a private chat: never saved (browser or PC), never synced, and
// nothing from it is remembered (no memory facts, no notebook mistakes). Gone on refresh.
const PRIVATE_CMD = /^\/(incognito|ignore-conv)\b\s*/i;

async function send(text) {
  text = (text ?? els.input.value).trim();
  if (busy || window.Attach.pending()) return;
  if (PRIVATE_CMD.test(text)) {
    text = text.replace(PRIVATE_CMD, '').trim();
    const cur = currentChat();
    if (cur && !cur.messages.length) chats = chats.filter((c) => c !== cur);   // replace an empty "New chat"
    if (!cur?.private || cur.messages.length) newChat(true);
    els.input.value = '';
    autosize();
    renderAll();
    if (!text && !window.Attach.count()) return;          // just the command: wait for the first message
  }
  // "/story mira tom: …" starts a Storyteller chat with saved characters (characters.js).
  const story = await window.Characters.start(text, () => {
    const cur = currentChat();
    if (cur && !cur.messages.length && !cur.private) chats = chats.filter((c) => c !== cur);
    return newChat();
  });
  if (story !== null) {
    text = story;
    els.input.value = '';
    autosize();
    renderAll();
    if (!text && !window.Attach.count()) return;
  }
  const attachments = window.Attach.take();
  if (!text && !attachments.length) return;
  const chat = currentChat() || newChat();
  if (!chat.messages.length && !chat.story) {          // a story chat already has its 📖 title
    const t = text || attachments.map((a) => a.name).join(', ');
    chat.title = t.length > 42 ? t.slice(0, 42) + '…' : t;
  }
  const m = { role: 'user', content: text };
  if (attachments.length) m.attachments = attachments;
  window.Actions.onUserMessage(chat);      // a new message skips any action still waiting
  window.Runner.onUserMessage(chat);
  chat.messages.push(m);
  els.input.value = '';
  autosize();
  // "study web for 3 hours" starts study mode instead of a normal reply (study.js).
  if (!attachments.length && await window.Study.maybeStart(chat, text)) return;
  await generate(chat);
}

async function regenerate() {
  const chat = currentChat();
  if (busy || !chat) return;
  if (chat.messages.at(-1)?.role === 'assistant') chat.messages.pop();
  if (!chat.messages.length) return;
  await generate(chat);
}

async function generate(chat) {
  const msg = { role: 'assistant', content: '' };
  chat.messages.push(msg);
  chat.updated = Date.now();
  save(); renderAll();
  // The reply's element on screen, looked up each time: anything that redraws the chat
  // meanwhile (closing Settings, for one) replaces it, and writing into the old one
  // left the reply blank until a refresh. null while another chat is open.
  const row = () => (currentChat() === chat ? els.messages.lastElementChild : null);
  const show = (streaming) => { const r = row(); if (r) fillAssistant(r, msg, true, streaming); };
  setBusy(true);
  show(true);

  controller = new AbortController();
  let t0 = 0; // set at the first token, so time spent queued doesn't count
  let chunks = 0;
  let pending = false;
  let finished = false;
  const paint = () => {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => {
      pending = false;
      if (finished) return;
      show(true);
      scrollToBottom();
    });
  };

  try {
    // Sent while the model is still loading (right after start.bat)? Wait for it.
    if (!(await waitForModel(row, controller.signal))) {
      throw controller.signal.aborted ? new DOMException('Stopped', 'AbortError') : new Error('offline');
    }
    show(true);
    // Web Dev / Coder: look the question up in the offline docs first (library.js).
    const refs = await window.Library.lookup(chat);
    if (refs.length) msg.sources = refs.map(({ source, title, heading, ref }) => ({ source, title, heading, ref }));
    const res = await fetch(API + '/v1/chat/completions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        messages: buildContext(chat, refs), stream: true,
        max_tokens: replyTokens(), temperature: settings.temperature,
        top_p: 0.92, rep_pen: 1.08,
      }),
      signal: controller.signal,
    });
    if (!res.ok) throw new Error(`Server returned ${res.status}`);
    const reader = res.body.getReader();
    const dec = new TextDecoder();
    let buf = '';
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let nl;
      while ((nl = buf.indexOf('\n')) >= 0) {
        const line = buf.slice(0, nl).trim();
        buf = buf.slice(nl + 1);
        if (!line.startsWith('data:')) continue;
        const data = line.slice(5).trim();
        if (data === '[DONE]') continue;
        try {
          const delta = JSON.parse(data).choices?.[0]?.delta?.content;
          if (delta) {
            if (!chunks) t0 = performance.now();
            msg.content += delta; chunks++; paint();
          }
        } catch { /* partial or keep-alive line */ }
      }
    }
  } catch (e) {
    if (e.name === 'AbortError') msg.stopped = true;
    else {
      msg.error = (await checkServer())
        ? `Something went wrong: ${e.message}`
        : 'Cygwah didn\'t come online within 3 minutes. Check the KoboldCpp window ' +
          '(start it with start.bat if it\'s closed), then press Regenerate.';
    }
  }

  finished = true;
  const secs = Math.max((performance.now() - t0) / 1000, 0.001);
  msg.content = msg.content.trim();
  if (!msg.error && !msg.content) msg.content = '*(stopped)*';
  if (chunks > 1) msg.stats = `${chunks} tokens · ${(chunks / secs).toFixed(1)} tok/s`;
  controller = null;
  setBusy(false);
  chat.updated = Date.now();
  save();
  show(false);
  // Drop the "Regenerate" button from older replies.
  const last = row();
  els.messages.querySelectorAll('.msg.assistant').forEach((r) => {
    if (r !== last) r.querySelectorAll('.meta button.show').forEach((b) => b.remove());
  });
  scrollToBottom();
  // Did he ask to run a command or change a file? Show it / run it (actions.js).
  // (Not for a reply you stopped: its action block may be cut off halfway.)
  if (!msg.error && !msg.stopped && chunks) await window.Memory.afterReply(chat, msg);   // ```remember (memory.js)
  if (!msg.error && !msg.stopped && chunks) await window.Actions.afterReply(chat, msg);
  // Coder / Web Dev: run the code he just wrote and let him fix it if it fails (runner.js).
  if (!msg.error && !msg.stopped && chunks) await window.Runner.afterReply(chat, msg);
}

// True once KoboldCpp answers. While it's loading a model (10 s to over a minute),
// shows a note in the reply and checks again every 2 s, for up to 3 minutes.
async function waitForModel(row, signal) {
  if (await checkServer()) return true;
  const t0 = Date.now();
  while (Date.now() - t0 < 180000 && !signal.aborted) {
    const s = Math.round((Date.now() - t0) / 1000);
    const content = row()?.querySelector('.content');
    if (content) content.innerHTML = `<div class="waking">Cygwah is still waking up (loading the model)… ${s} s. Your message will send by itself.</div>`;
    await new Promise((r) => setTimeout(r, 2000));
    if (await checkServer()) return true;
  }
  return false;
}

function stop() {
  if (controller) controller.abort();
  fetch(API + '/api/extra/abort', { method: 'POST' }).catch(() => {});
}

function setBusy(b) {
  busy = b;
  els.send.classList.toggle('busy', b);
  els.send.title = b ? 'Stop' : 'Send (Enter)';
  updateSendState();
}
function updateSendState() {
  const a = window.Attach;
  const nothing = !els.input.value.trim() && !(a && a.count());
  els.send.disabled = !busy && (nothing || !!(a && a.pending()));
}
function autosize() {
  els.input.style.height = 'auto';
  els.input.style.height = Math.min(els.input.scrollHeight, 220) + 'px';
  updateSendState();
}

// ---------- Settings ----------
function applyPreset(key) {
  settings.preset = key;
  if (key !== 'custom') Object.assign(settings, presetValues(key));
  save();
  els.presetPill.textContent = '◆ ' + PRESETS[key].name;
  syncSettingsForm();
}
function syncSettingsForm() {
  els.presets.querySelectorAll('.preset').forEach((b) => b.classList.toggle('active', b.dataset.key === settings.preset));
  els.systemPrompt.value = settings.systemPrompt;
  els.temperature.value = settings.temperature;
  els.maxTokens.value = settings.maxTokens;
  els.tempVal.textContent = Number(settings.temperature).toFixed(2);
  els.maxVal.textContent = settings.maxTokens + ' tokens';
}
function openSettings() { syncSettingsForm(); els.settings.hidden = false; }
function closeSettings() { els.settings.hidden = true; renderAll(); }

for (const [key, p] of Object.entries(PRESETS)) {
  const b = document.createElement('button');
  b.className = 'preset';
  b.type = 'button';
  b.dataset.key = key;
  b.textContent = p.name;
  b.onclick = () => applyPreset(key);
  els.presets.appendChild(b);
}
els.systemPrompt.oninput = () => {
  settings.systemPrompt = els.systemPrompt.value;
  settings.preset = 'custom';
  syncSettingsForm(); save();
};
els.temperature.oninput = () => { settings.temperature = +els.temperature.value; syncSettingsForm(); save(); };
els.maxTokens.oninput = () => { settings.maxTokens = +els.maxTokens.value; syncSettingsForm(); save(); };
$('openSettings').onclick = openSettings;
els.presetPill.onclick = openSettings;
$('closeSettings').onclick = closeSettings;
$('saveSettings').onclick = closeSettings;
els.settings.onclick = (e) => { if (e.target === els.settings) closeSettings(); };
$('clearAll').onclick = (e) => {
  const btn = e.currentTarget;
  if (!btn.classList.contains('armed')) {
    btn.classList.add('armed');
    btn.textContent = 'Click again to delete all';
    setTimeout(() => { btn.classList.remove('armed'); btn.textContent = 'Delete all chats'; }, 3000);
    return;
  }
  if (busy) stop();
  chats = []; currentId = null; save(); closeSettings();
};

// ---------- Events ----------
els.composer.onsubmit = (e) => { e.preventDefault(); busy ? stop() : send(); };
els.input.addEventListener('input', autosize);
els.input.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!busy) send(); }
});
$('newChat').onclick = () => {
  if (busy) return;
  const c = currentChat();
  if (!c || c.messages.length) newChat();
  save(); renderAll(); closeMobileSidebar(); els.input.focus();
};
const isMobile = () => window.matchMedia('(max-width: 820px)').matches;
function closeMobileSidebar() { if (isMobile()) els.app.classList.remove('open'); }
$('toggleSidebar').onclick = () => els.app.classList.toggle(isMobile() ? 'open' : 'collapsed');
els.messages.addEventListener('click', (e) => {
  const btn = e.target.closest('.copy-code');
  if (btn) {
    navigator.clipboard.writeText(btn.closest('.code').querySelector('code').textContent);
    btn.textContent = 'Copied ✓';
    setTimeout(() => (btn.textContent = 'Copy'), 1200);
  }
});
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !els.settings.hidden) closeSettings(); });

// ---------- Boot ----------
// After every script has loaded: drawing the chats needs attach.js, chattools.js and
// library.js, which load after this file. (Booting earlier crashed on chats with files.)
document.addEventListener('DOMContentLoaded', () => {
  if (currentId && !currentChat()) currentId = null;
  if (!ON_PC) document.querySelector('.sidebar-foot')?.remove();   // that link only works on the PC
  renderAll();
  autosize();
  els.input.focus();
  pollServer();
});
