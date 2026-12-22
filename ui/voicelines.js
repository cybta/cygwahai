// Voice-tools teamwork: Cygwah writes dialogue straight into your voice-tools projects
// (bridge/voicetools.py). He ends a reply with
//   ```voicelines Carpentry Sim > Chapter 1: Sawdust > Calling Grandpa
//   Grandpa: Bring the good chisel this time.
//   You: Which one is the good one?
//   ```
// (a first line "description: …" describes a new event). It shows as a card: Apply adds
// the lines (the project file is backed up first), then "🔊 Generate voices" runs
// voice-tools for the new lines. Each change asks you: it's outside his workspace.
// Used by actions.js (parsing, the queue, cards); its prompt only appears when you talk
// about dialogue, voices or scenes, to save memory.
(function () {
  let api = null, projects = [];
  const ABOUT = /\b(dialog|dialogue|voice|voices|lines?|script|scene|cutscene|conversation|npc|character|chapter|says?|said|talk)\b/i;

  async function init(apiFn) {
    api = apiFn;
    try { projects = (await api('voice/projects')).projects || []; } catch { projects = []; }
  }

  function prompt(lastAsk) {
    if (!projects.length || !ABOUT.test(lastAsk || '')) return '';
    const F = '```';
    const list = projects.map((p) => `- ${p.name}: characters ${p.characters.join(', ')}; chapters ` +
      p.chapters.map((c) => `"${c.chapter}" (events: ${c.events.slice(-4).join(' / ')}${c.events.length > 4 ? ' …' : ''})`).join(', ')).join('\n');
    return `\n\nVOICE-TOOLS: you can add spoken dialogue to the user's game voice projects. End your reply with\n` +
      `${F}voicelines <project> > <chapter> > <event>\ndescription: (only for a new event: one sentence)\n<Character>: <line>\n<Character>: <line>\n${F}\n` +
      `Use only these characters (exact names); short, natural spoken lines; a new event name creates the event. Projects:\n${list}`;
  }

  function parse(head, body) {
    const [project, chapter, event] = head.split('>').map((s) => s.trim());
    const lines = [], rest = body.split('\n');
    let description = '';
    for (const l of rest) {
      const m = /^\s*(?:[-*]\s*)?([^:]{1,40}):\s*(.+)$/.exec(l);
      if (!m) continue;
      if (/^description$/i.test(m[1].trim())) description = m[2].trim();
      else lines.push({ character: m[1].trim().replace(/\*+/g, ''), line: m[2].trim().replace(/^["“]|["”]$/g, '') });
    }
    return { project: project || '', chapter: chapter || '', event: event || '', description, lines };
  }

  async function perform(a) {
    if (!a.project || !a.chapter || !a.event) throw new Error('The header needs: project > chapter > event.');
    const r = await api('voice/add', { project: a.project, chapter: a.chapter, event: a.event, lines: a.lines, description: a.description });
    a.added = r.added;
    a.done = `Added ${r.added.length} line${r.added.length === 1 ? '' : 's'} to ${r.project} › ${r.chapter} › ${r.event}` +
      (r.newEvent ? ' (new event)' : '') + '. The project was backed up first.';
    a.project = r.project;
    return `[Result: added ${r.added.length} lines to ${r.project} > ${r.chapter} > ${r.event}: ${r.added.map((x) => x.name).join(', ')}]`;
  }

  // The card body: the lines, and after Apply the Generate button with its output.
  function body(a, el, rerender) {
    const t = document.createElement('div');
    t.className = 'vl-lines';
    t.innerHTML = `<div class="act-note"></div>` + a.lines.map(() => '<div class="vl-line"><b></b><span></span></div>').join('');
    t.querySelector('.act-note').textContent = `${a.project} › ${a.chapter} › ${a.event}` + (a.description ? ` (new event: ${a.description})` : '');
    t.querySelectorAll('.vl-line').forEach((row, i) => {
      row.querySelector('b').textContent = a.lines[i].character;
      row.querySelector('span').textContent = a.lines[i].line;
    });
    el.appendChild(t);
    if (a.status !== 'done') return;
    if (a.gen?.output?.length) {
      const out = document.createElement('pre');
      out.className = 'act-out';
      out.textContent = a.gen.output.slice(-20).join('\n');
      el.appendChild(out);
    }
    if (!a.gen || a.gen.done) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'ghost';
      b.textContent = a.gen?.done ? '🔊 Generate again' : '🔊 Generate voices';
      b.title = 'Runs voice-tools for the new and changed lines (Kokoro is quick; Chatterbox voices take ~30 s a line)';
      b.onclick = () => generate(a, rerender);
      const row = document.createElement('div');
      row.className = 'act-buttons';
      row.appendChild(b);
      el.appendChild(row);
    }
  }

  async function generate(a, rerender) {
    a.gen = { output: ['Starting voice-tools…'], done: false };
    rerender();
    try {
      const j = await api('voice/generate', { project: a.project });
      let next = 0;
      for (;;) {
        await new Promise((r) => setTimeout(r, 1000));
        const v = await api(`job/${j.id}?since=${next}`);
        next = v.next;
        a.gen.output.push(...v.lines);
        if (v.done) { a.gen.output.push(v.code === 0 ? '✓ Voices made.' : `✗ voice-tools stopped (exit code ${v.code}).`); break; }
        rerender();
      }
    } catch (e) { a.gen.output.push('✗ ' + e.message); }
    a.gen.done = true;
    rerender();
  }

  window.VoiceLines = { init, prompt, parse, perform, body };
})();
