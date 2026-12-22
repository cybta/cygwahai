// Voice input for Cygwah: record from the mic, stop when you go quiet,
// send the audio to the local "ears" server (bridge/server.py, Whisper on the CPU),
// put the words in the message box and (optionally) send them.
// Loaded after app.js; uses its globals: els, settings, save, send, busy.
(function () {
  const EARS = '/api/ears';
  const RATE = 16000;
  const SILENCE_END = 1.4;   // seconds of quiet after speech that ends the recording
  const NO_SPEECH = 8;       // give up if nothing is said for this long
  const MAX_SECONDS = 30;    // Whisper's window

  const mic = document.getElementById('mic');
  const autoSend = document.getElementById('voiceAutoSend');
  let state = 'off';         // off | loading | ready | listening | thinking
  let rec = null;

  if (settings.voiceAutoSend === undefined) settings.voiceAutoSend = true;
  autoSend.checked = settings.voiceAutoSend;
  autoSend.onchange = () => { settings.voiceAutoSend = autoSend.checked; save(); };

  function setState(s, title) {
    state = s;
    mic.dataset.state = s;
    mic.disabled = s === 'off' || s === 'loading' || s === 'thinking';
    mic.title = title || {
      ready: 'Talk (click, speak, then pause)',
      listening: 'Listening… click to stop',
      thinking: 'Turning your speech into text…',
    }[s] || '';
    els.input.placeholder = s === 'listening' ? 'Listening…' : s === 'thinking' ? 'Transcribing…' : 'Message Cygwah…';
  }

  async function checkEars() {
    if (!window.isSecureContext || !navigator.mediaDevices) {
      // Browsers only allow the microphone on https pages and on the PC itself.
      return setState('off', 'The microphone only works on the PC itself (browsers block it on plain http network pages). Type instead.');
    }
    if (location.protocol === 'file:') {
      return setState('off', 'Voice needs the page opened by start.bat (http://127.0.0.1:5002)');
    }
    try {
      const s = await (await fetch(EARS, { cache: 'no-store' })).json();
      if (s.ready) { if (state === 'off' || state === 'loading') setState('ready'); return; }
      setState(s.error ? 'off' : 'loading', s.error ? 'Speech recognition failed: ' + s.error : 'Speech recognition is loading…');
      if (!s.error) setTimeout(checkEars, 1500);
    } catch {
      setState('off', 'Speech recognition is not running. Start Cygwah with start.bat');
      setTimeout(checkEars, 5000);
    }
  }

  async function start() {
    if (busy) return;
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
    } catch (e) {
      return flashTitle('Microphone blocked or missing: ' + e.message);
    }
    const ctx = new AudioContext({ sampleRate: RATE });
    const src = ctx.createMediaStreamSource(stream);
    const node = ctx.createScriptProcessor(2048, 1, 1);
    const chunks = [];
    let heard = 0, quiet = 0, total = 0, noise = 0.01, spoke = false;

    node.onaudioprocess = (ev) => {
      const data = new Float32Array(ev.inputBuffer.getChannelData(0));
      chunks.push(data);
      const secs = data.length / ctx.sampleRate;
      total += secs;
      let sum = 0;
      for (let i = 0; i < data.length; i++) sum += data[i] * data[i];
      const rms = Math.sqrt(sum / data.length);
      if (total < 0.35) noise = Math.max(noise * 0.5, rms);        // learn the room's hum
      const loud = rms > Math.max(0.018, noise * 2.5);
      mic.style.setProperty('--level', Math.min(1, rms * 12).toFixed(2));
      if (loud) { heard += secs; quiet = 0; if (heard > 0.25) spoke = true; } else quiet += secs;
      if ((spoke && quiet > SILENCE_END) || (!spoke && total > NO_SPEECH) || total > MAX_SECONDS) stop();
    };
    src.connect(node);
    node.connect(ctx.destination);
    rec = { ctx, stream, node, src, chunks, spoke: () => spoke };
    setState('listening');
  }

  async function stop() {
    if (!rec) return;
    const r = rec;
    rec = null;
    r.node.onaudioprocess = null;
    r.src.disconnect();
    r.node.disconnect();
    r.stream.getTracks().forEach((t) => t.stop());
    const rate = r.ctx.sampleRate;
    r.ctx.close();
    mic.style.setProperty('--level', 0);
    if (!r.spoke()) { setState('ready'); return flashTitle("Didn't hear anything"); }

    setState('thinking');
    try {
      const res = await fetch(EARS + '/transcribe', {
        method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: toWav(r.chunks, rate),
      });
      const j = await res.json();
      if (!res.ok) throw new Error(j.detail || res.status);
      setState('ready');
      if (!j.text) return flashTitle("Couldn't make out any words");
      const before = els.input.value.trim();
      els.input.value = before ? before + ' ' + j.text : j.text;
      autosize();
      if (settings.voiceAutoSend && !busy) send(); else els.input.focus();
    } catch (e) {
      setState('ready');
      flashTitle('Transcription failed: ' + e.message);
    }
  }

  function toWav(chunks, rate) {
    const n = chunks.reduce((a, c) => a + c.length, 0);
    const buf = new ArrayBuffer(44 + n * 2);
    const v = new DataView(buf);
    const str = (o, s) => [...s].forEach((ch, i) => v.setUint8(o + i, ch.charCodeAt(0)));
    str(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); str(8, 'WAVE'); str(12, 'fmt ');
    v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true);
    v.setUint16(34, 16, true); str(36, 'data'); v.setUint32(40, n * 2, true);
    let o = 44;
    for (const c of chunks) {
      for (let i = 0; i < c.length; i++, o += 2) v.setInt16(o, Math.max(-1, Math.min(1, c[i])) * 0x7fff, true);
    }
    return new Blob([buf], { type: 'audio/wav' });
  }

  function flashTitle(msg) {
    const old = els.input.placeholder;
    els.input.placeholder = msg;
    setTimeout(() => { if (els.input.placeholder === msg) els.input.placeholder = old; }, 2500);
  }

  mic.onclick = () => (state === 'listening' ? stop() : state === 'ready' && start());
  // Ctrl+M toggles the mic from anywhere on the page.
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey && e.key.toLowerCase() === 'm') { e.preventDefault(); mic.click(); }
  });

  setState('off');
  checkEars();
})();
