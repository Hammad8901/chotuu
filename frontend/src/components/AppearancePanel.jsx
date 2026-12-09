import React, { useEffect, useRef, useState } from 'react';
import { useFx, setFxMode } from '../theme/perf';
import { THEMES, themeForHour, THEME_BY_ID } from '../theme/themes';
import { setVoicePrefs, voicePrefs, say, unlockAudio, readPrefs, setReadPrefs, readAloud, READ_VOICES } from '../voice/voice';

function Swatch({ theme, dark }) {
  const p = dark ? theme.dark : theme.light;
  return (
    <span className="flex h-9 w-full overflow-hidden rounded-md border" style={{ borderColor: p.line, background: p.bg }}>
      <span className="w-1/4" style={{ background: p.panel }} />
      <span className="flex flex-1 items-center gap-1 px-1.5">
        <span className="h-3.5 w-3.5 rounded-full" style={{ background: `radial-gradient(circle at 35% 30%, ${p.accent2}, ${p.accent})` }} />
        <span className="h-1.5 flex-1 rounded-full" style={{ background: p.soft, opacity: 0.5 }} />
        <span className="h-3 w-5 rounded-sm" style={{ background: p.user }} />
      </span>
    </span>
  );
}

const BRAINS = [
  { id: 'smart', name: 'Smart — Qwen3.6 35B (MoE)', blurb: 'Deeper answers and 4× longer memory per chat. About 44 tokens a second.' },
  { id: 'fast', name: 'Fast — Qwen2.5-Coder 14B', blurb: 'Snappier, about 60 words a second. Also the automatic backup.' },
];

const IMAGE_ENGINES = [
  { id: 'chroma', name: 'Chroma1-HD', blurb: 'Detailed, uncensored, follows long prompts. About a minute per image.' },
  { id: 'flux', name: 'FLUX.1-schnell', blurb: 'Fast drafts, about 15 seconds per image.' },
  { id: 'flux_dev', name: 'FLUX.1-dev', blurb: 'High quality and prompt accuracy. Slower: 20+ steps, around a minute or two.' },
  { id: 'sdxl', name: 'Stable Diffusion XL', blurb: 'Quick (5-10 seconds), huge style range. Shorter prompts work best.' },
];

const QUALITIES = [
  { id: 'draft', label: 'Draft' },
  { id: 'standard', label: 'Standard' },
  { id: 'max', label: 'Max detail' },
];

const MODES = [
  { id: 'light', label: 'Light' },
  { id: 'dark', label: 'Dark' },
  { id: 'system', label: 'Match Windows' },
];

export default function AppearancePanel({ appearance, onClose }) {
  const { themeId, mode, dark, update } = appearance;
  const [voice, setVoice] = useState(voicePrefs);
  const [engine, setEngine] = useState(() => localStorage.getItem('chotuu.imageEngine') || 'chroma');
  const chooseEngine = (id) => { localStorage.setItem('chotuu.imageEngine', id); setEngine(id); };
  // only engines that are really installed are listed, plus any image model added from Settings → Models
  const [installed, setInstalled] = useState(null);
  useEffect(() => {
    fetch('/api/models').then(r => r.json()).then(setInstalled).catch(() => {});
  }, []);
  const engineList = (() => {
    const ready = installed?.image_engines_ready;
    const extra = (installed?.models || []).filter(m => m.kind === 'image' && m.status === 'ready' && !IMAGE_ENGINES.some(e => e.id === m.id))
      .map(m => ({ id: m.id, name: m.name, blurb: `Added model (${(m.size / 1e9).toFixed(1)} GB).` }));
    const all = [...IMAGE_ENGINES, ...extra];
    return ready ? all.filter(e => ready.includes(e.id)) : all;
  })();
  const [brain, setBrain] = useState(() => localStorage.getItem('chotuu.brain') || 'smart');
  const chooseBrain = (id) => { localStorage.setItem('chotuu.brain', id); setBrain(id); };
  const [quality, setQuality] = useState(() => localStorage.getItem('chotuu.imageQuality') || 'standard');
  const chooseQuality = (id) => { localStorage.setItem('chotuu.imageQuality', id); setQuality(id); };
  const [reading, setReadingPrefs] = useState(readPrefs);
  const changeReading = (patch) => setReadingPrefs(setReadPrefs(patch));
  const ref = useRef(null);
  const autoTheme = THEME_BY_ID[themeForHour(new Date().getHours())];

  useEffect(() => {
    const onDown = (e) => { if (ref.current && !ref.current.contains(e.target)) onClose(); };
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('pointerdown', onDown);
    window.addEventListener('keydown', onKey);
    return () => { window.removeEventListener('pointerdown', onDown); window.removeEventListener('keydown', onKey); };
  }, [onClose]);

  const changeVoice = (patch) => setVoice(setVoicePrefs(patch));

  return (
    <div
      ref={ref}
      role="dialog"
      aria-label="Appearance and voice"
      className="absolute right-3 top-14 z-40 max-h-[calc(100vh-5rem)] w-[22rem] max-w-[calc(100vw-1.5rem)] overflow-y-auto rounded-2xl border border-line bg-surface p-4 text-ink shadow-2xl"
    >
      <h2 className="mb-2 text-sm font-semibold">Theme</h2>
      <div className="grid grid-cols-2 gap-2">
        <button
          onClick={() => update({ themeId: 'auto' })}
          className={`rounded-xl border p-2 text-left transition ${themeId === 'auto' ? 'border-accent ring-1 ring-accent' : 'border-line hover:border-faint'}`}
        >
          <Swatch theme={autoTheme} dark={dark} />
          <span className="mt-1.5 block text-xs font-semibold">Auto</span>
          <span className="block text-[11px] text-soft">Follows the time of day — now {autoTheme.name}</span>
        </button>
        {THEMES.map(t => (
          <button
            key={t.id}
            onClick={() => update({ themeId: t.id })}
            className={`rounded-xl border p-2 text-left transition ${themeId === t.id ? 'border-accent ring-1 ring-accent' : 'border-line hover:border-faint'}`}
          >
            <Swatch theme={t} dark={dark} />
            <span className="mt-1.5 block text-xs font-semibold">{t.name}</span>
            <span className="block text-[11px] leading-snug text-soft">{t.blurb}</span>
          </button>
        ))}
      </div>

      <h2 className="mb-2 mt-4 text-sm font-semibold">Mode</h2>
      <div className="flex rounded-xl border border-line p-1" role="radiogroup" aria-label="Light or dark mode">
        {MODES.map(m => (
          <button
            key={m.id}
            role="radio"
            aria-checked={mode === m.id}
            onClick={() => update({ mode: m.id })}
            className={`flex-1 rounded-lg py-1.5 text-xs transition ${mode === m.id ? 'bg-accent text-onaccent' : 'text-soft hover:text-ink'}`}
          >
            {m.label}
          </button>
        ))}
      </div>

      <h2 className="mb-2 mt-4 text-sm font-semibold">Brain</h2>
      <div className="space-y-1.5" role="radiogroup" aria-label="Brain">
        {BRAINS.map(b => (
          <label key={b.id} className={`flex cursor-pointer items-start gap-2 rounded-xl border p-2 text-xs transition ${brain === b.id ? 'border-accent bg-accent/10' : 'border-line hover:border-faint'}`}>
            <input type="radio" name="brain" checked={brain === b.id} onChange={() => chooseBrain(b.id)}
              className="mt-0.5 border-line text-accent focus:ring-accent" />
            <span>
              <span className="block font-semibold">{b.name}</span>
              <span className="block text-soft">{b.blurb}</span>
            </span>
          </label>
        ))}
      </div>

      <h2 className="mb-2 mt-4 text-sm font-semibold">Your name</h2>
      <input defaultValue={localStorage.getItem('chotuu.name') || ''} placeholder="Used in the greeting (stored only in this browser)"
        onChange={e => localStorage.setItem('chotuu.name', e.target.value.trim())}
        className="w-full rounded-lg border-line bg-bg px-2 py-1 text-xs text-ink placeholder:text-faint" />

      <h2 className="mb-2 mt-4 text-sm font-semibold">Image engine</h2>
      <div className="space-y-1.5" role="radiogroup" aria-label="Image engine">
        {engineList.map(e => (
          <label key={e.id} className={`flex cursor-pointer items-start gap-2 rounded-xl border p-2 text-xs transition ${engine === e.id ? 'border-accent bg-accent/10' : 'border-line hover:border-faint'}`}>
            <input type="radio" name="engine" checked={engine === e.id} onChange={() => chooseEngine(e.id)}
              className="mt-0.5 border-line text-accent focus:ring-accent" />
            <span>
              <span className="block font-semibold">{e.name}</span>
              <span className="block text-soft">{e.blurb}</span>
            </span>
          </label>
        ))}
      </div>

      <div className="mt-2 flex rounded-xl border border-line p-1" role="radiogroup" aria-label="Image quality">
        {QUALITIES.map(q => (
          <button key={q.id} role="radio" aria-checked={quality === q.id} onClick={() => chooseQuality(q.id)}
            className={`flex-1 rounded-lg py-1.5 text-xs transition ${quality === q.id ? 'bg-accent text-onaccent' : 'text-soft hover:text-ink'}`}>
            {q.label}
          </button>
        ))}
      </div>
      <p className="mt-1.5 text-[11px] leading-snug text-soft">
        Edits use Qwen-Image-Edit-2511: attach a picture (or press “Edit this”) and describe the change. Draft and Standard edit in about 35 seconds. <b>Max detail</b> switches edits to high-quality mode: 24 careful steps with real guidance, so it follows your instruction much more closely, but takes roughly 5-8 minutes.
      </p>

      <h2 className="mb-2 mt-4 text-sm font-semibold">Read replies aloud</h2>
      <label className="flex items-center justify-between gap-3 text-xs">
        <span className="text-soft">Read every reply automatically (or press 🔊 under any reply)</span>
        <input type="checkbox" checked={reading.auto} onChange={e => changeReading({ auto: e.target.checked })}
          className="h-4 w-4 rounded border-line text-accent focus:ring-accent" />
      </label>
      <div className="mt-2 flex items-center gap-2">
        <select value={reading.voice} onChange={e => changeReading({ voice: e.target.value })} aria-label="Reading voice"
          className="flex-1 rounded-lg border-line bg-bg py-1 text-xs text-ink focus:border-accent focus:ring-accent">
          {READ_VOICES.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}
        </select>
        <button onClick={() => readAloud('Good evening, sir. All systems are online, and I am at your disposal.', 'test')}
          className="rounded-lg border border-line px-2 py-1 text-xs hover:border-accent">
          Test
        </button>
      </div>
      <div className="mt-2 flex items-center gap-2 text-xs text-soft">
        <span>Speed</span>
        <input type="range" min="0.8" max="1.3" step="0.05" value={reading.speed} aria-label="Reading speed"
          onChange={e => changeReading({ speed: Number(e.target.value) })} className="flex-1 accent-[rgb(var(--c-accent))]" />
        <label className="flex items-center gap-1">
          <input type="checkbox" checked={reading.effect} onChange={e => changeReading({ effect: e.target.checked })}
            className="h-3.5 w-3.5 rounded border-line text-accent focus:ring-accent" />
          Suit effect
        </label>
      </div>

      <h2 className="mb-2 mt-4 text-sm font-semibold">Voice lines</h2>
      <label className="flex items-center justify-between gap-3 text-xs">
        <span className="text-soft">Chotuu speaks on start, when you ask, when he's done, and on errors</span>
        <input
          type="checkbox"
          checked={voice.enabled}
          onChange={e => changeVoice({ enabled: e.target.checked })}
          className="h-4 w-4 rounded border-line text-accent focus:ring-accent"
        />
      </label>
      <div className="mt-2 flex items-center gap-2">
        <input
          type="range" min="0" max="1" step="0.05" value={voice.volume}
          onChange={e => changeVoice({ volume: Number(e.target.value) })}
          disabled={!voice.enabled}
          aria-label="Voice volume"
          className="flex-1 accent-[rgb(var(--c-accent))]"
        />
        <button
          onClick={() => { unlockAudio(); say('task.acknowledge'); }}
          disabled={!voice.enabled}
          className="rounded-lg border border-line px-2 py-1 text-xs hover:border-accent disabled:opacity-40"
        >
          Play a line
        </button>
      </div>
      <PhonePings />

      <p className="mt-3 text-[10px] leading-snug text-faint">
        Voice lines: “J.A.R.V.I.S.” openpeon pack by FlynnCruse, CC BY-NC 4.0. Reading voice: fan-made Piper
        “jarvis” model by jgkawell. Both personal use only.
      </p>
    </div>
  );
}

// How much animation to run. Auto picks for this device (and lowers itself if it struggles); the rest are manual.
const FX_LABEL = { minimal: 'Minimal', low: 'Low', medium: 'Medium', high: 'High' };
function Effects() {
  const fx = useFx();
  const choices = [['auto', 'Auto'], ['high', 'High'], ['medium', 'Medium'], ['low', 'Low'], ['off', 'Off']];
  return (
    <>
      <h2 className="mb-2 mt-4 text-sm font-semibold">Visual effects</h2>
      <div className="flex flex-wrap gap-1" role="radiogroup" aria-label="Visual effects level">
        {choices.map(([id, label]) => (
          <button key={id} role="radio" aria-checked={fx.mode === id} onClick={() => setFxMode(id)}
            className={`rounded-lg border px-2.5 py-1 text-xs transition ${fx.mode === id ? 'border-accent bg-accent/15 text-ink' : 'border-line text-soft hover:border-accent'}`}>
            {label}
          </button>
        ))}
      </div>
      <p className="mt-1.5 text-[11px] leading-snug text-faint">
        Now running: <b className="text-soft">{FX_LABEL[fx.tier]}</b>{fx.mode === 'auto' ? ' (picked for this device)' : ''}.
        Lower levels use less battery and run smoother on older devices.
      </p>
    </>
  );
}

// Scheduled jobs: on/off, time, days, run now. Describe a new one in plain words and it appears here.
const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

function Automations() {
  const [data, setData] = useState(null);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const load = () => fetch('/api/automations').then(r => r.json()).then(setData).catch(() => {});
  useEffect(() => {
    load();
    const t = setInterval(load, 8000);
    return () => clearInterval(t);
  }, []);
  const save = (id, body) => fetch(`/api/automations/${id}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }).then(load);
  const runNow = (id) => fetch(`/api/automations/${id}/run`, { method: 'POST' }).then(() => setTimeout(load, 1500));
  const remove = (j) => window.confirm(`Delete "${j.name}"?`) && fetch(`/api/automations/${j.id}`, { method: 'DELETE' }).then(load);
  const create = async () => {
    if (!text.trim() || busy) return;
    setBusy(true);
    setMsg('');
    try {
      const r = await fetch('/api/automations', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }),
      });
      const j = await r.json();
      if (!r.ok) throw new Error(j.detail || 'failed');
      setText('');
      setMsg(`Added "${j.name}" at ${j.time}.`);
      load();
    } catch (e) {
      setMsg(`Couldn't add it: ${e.message}`);
    }
    setBusy(false);
  };
  if (!data) return null;
  const c = data.clips || {};
  return (
    <>
      <h2 className="mb-2 mt-4 text-sm font-semibold">Automations</h2>
      <div className="mb-2 rounded-xl border border-line p-2">
        <textarea value={text} onChange={e => setText(e.target.value)} rows={2}
          placeholder={'Describe it: "every weekday at 6pm check my YouTube stats and ping me a summary"'}
          className="w-full resize-none rounded-lg border-line bg-bg px-2 py-1 text-xs text-ink placeholder:text-faint"
          onKeyDown={e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) create(); }} />
        <div className="mt-1 flex items-center gap-2">
          <button onClick={create} disabled={busy || !text.trim()}
            className="rounded-lg border border-accent bg-accent/15 px-2.5 py-1 text-xs font-semibold text-ink disabled:opacity-40">
            {busy ? 'Adding…' : '+ Add automation'}
          </button>
          <span className="flex-1 truncate text-[11px] text-faint">{msg || 'The Butler does it on its own at that time.'}</span>
        </div>
      </div>
      {data.jobs.map(j => (
        <div key={j.id} className="mb-1.5 rounded-xl border border-line p-2 text-xs">
          <div className="flex items-center gap-2">
            <input type="checkbox" checked={!!j.enabled} onChange={e => save(j.id, { enabled: e.target.checked })}
              aria-label={`Enable ${j.name}`} className="h-4 w-4 rounded border-line text-accent focus:ring-accent" />
            <span className="flex-1 truncate font-medium text-ink" title={j.prompt || j.name}>{j.name}</span>
            <input type="time" value={j.time} onChange={e => save(j.id, { time: e.target.value })}
              className="rounded-md border-line bg-bg px-1 py-0.5 text-xs text-ink" aria-label="Time" />
          </div>
          {j.kind === 'prompt' && (
            <>
              <p className="mt-1 line-clamp-2 text-soft" title={j.prompt}>{j.prompt}</p>
              <div className="mt-1 flex flex-wrap items-center gap-1">
                {DAY_NAMES.map((d, i) => {
                  const on = !j.days?.length || j.days.includes(i);
                  return (
                    <button key={d} onClick={() => {
                      const cur = j.days?.length ? j.days : [0, 1, 2, 3, 4, 5, 6];
                      const next = cur.includes(i) ? cur.filter(x => x !== i) : [...cur, i];
                      save(j.id, { days: next.length === 7 ? [] : next });
                    }}
                      className={`rounded-md border px-1.5 py-0.5 text-[10px] ${on ? 'border-accent bg-accent/15 text-ink' : 'border-line text-faint'}`}>{d}</button>
                  );
                })}
              </div>
            </>
          )}
          {j.id === 'daily_clips' && (
            <p className="mt-1.5 text-soft">
              {c.approved || 0} approved creator(s){c.pending ? `, ${c.pending} waiting for you` : ''} ·{' '}
              {c.youtube?.ok ? <span className="text-ok">YouTube: {c.youtube.title}</span>
                : <span className="text-danger">YouTube not connected (see docs, Module 13)</span>} ·{' '}
              {c.uploads_today || 0}/{c.settings?.max_uploads_per_day ?? 6} uploads today · {c.settings?.privacy}
            </p>
          )}
          <div className="mt-1.5 flex items-center gap-2 text-faint">
            <span className="flex-1 truncate">{data.running.includes(j.id) ? 'running now…'
              : j.last_run ? `last: ${j.last_run.replace('T', ' ')} — ${j.last_result || ''}` : 'never run yet'}</span>
            <button onClick={() => runNow(j.id)} disabled={data.running.includes(j.id)}
              className="rounded-lg border border-line px-2 py-0.5 hover:border-accent disabled:opacity-40">Run now</button>
            {j.kind === 'prompt' && (
              <button onClick={() => remove(j)} className="rounded-lg border border-line px-2 py-0.5 hover:border-danger hover:text-danger">Delete</button>
            )}
          </div>
        </div>
      ))}
    </>
  );
}

// Models: paste a Hugging Face link (or describe one) and Chotuu downloads it into the right folder and registers it.
function Models() {
  const [data, setData] = useState(null);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [cands, setCands] = useState([]);
  const load = () => fetch('/api/models').then(r => r.json()).then(setData).catch(() => {});
  useEffect(() => {
    load();
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, []);
  const add = async (what) => {
    const q = what || text;
    if (!q.trim() || busy) return;
    setBusy(true);
    setMsg('');
    setCands([]);
    try {
      const r = await fetch('/api/models/add', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: q }),
      });
      const j = await r.json();
      if (j.started) { setText(''); setMsg(`Downloading ${j.started.name} (${(j.started.size / 1e9).toFixed(1)} GB)…`); }
      else if (j.candidates) { setCands(j.candidates); setMsg('Pick one:'); }
      else setMsg(j.error || j.detail || 'Could not add that.');
      load();
    } catch (e) {
      setMsg(`Could not add that: ${e.message}`);
    }
    setBusy(false);
  };
  const remove = (m) => window.confirm(`Remove "${m.name}" and delete its files?`)
    && fetch(`/api/models/${m.id}`, { method: 'DELETE' }).then(load);
  if (!data) return null;
  return (
    <>
      <h2 className="mb-2 mt-4 text-sm font-semibold">Models</h2>
      <p className="mb-2 text-[11px] text-faint">Pick which picture engine to use under "Image engine" above.</p>
      <div className="mb-2 rounded-xl border border-line p-2">
        <textarea value={text} onChange={e => setText(e.target.value)} rows={2}
          placeholder={'Paste a Hugging Face link, or say what you want: "add the SDXL base model"'}
          className="w-full resize-none rounded-lg border-line bg-bg px-2 py-1 text-xs text-ink placeholder:text-faint"
          onKeyDown={e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) add(); }} />
        <div className="mt-1 flex items-center gap-2">
          <button onClick={() => add()} disabled={busy || !text.trim()}
            className="rounded-lg border border-accent bg-accent/15 px-2.5 py-1 text-xs font-semibold text-ink disabled:opacity-40">
            {busy ? 'Looking…' : '+ Add model'}
          </button>
          <span className="flex-1 text-[11px] text-faint">{msg || 'Image models and language models (GGUF). It picks the right files and folder.'}</span>
        </div>
        {cands.map(c => (
          <button key={c.repo} onClick={() => add(c.repo)}
            className="mt-1 block w-full rounded-lg border border-line px-2 py-1 text-left text-[11px] hover:border-accent">
            <b>{c.repo}</b> <span className="text-faint">{c.tag || 'model'} · {c.downloads.toLocaleString()} downloads</span>
          </button>
        ))}
      </div>
      {data.models.length === 0 && <p className="text-xs text-faint">Nothing added yet. Built-in models (Chroma, FLUX, Qwen) are always available.</p>}
      {data.models.map(m => {
        const p = m.progress;
        const pct = p && p.total ? Math.min(100, Math.round((p.done / p.total) * 100)) : null;
        return (
          <div key={m.id} className="mb-1.5 rounded-xl border border-line p-2 text-xs">
            <div className="flex items-center gap-2">
              <span className="flex-1 truncate font-medium text-ink" title={m.repo}>{m.name}</span>
              <span className="rounded-md border border-line px-1.5 text-[10px] text-soft">{m.kind}{m.quant ? ` ${m.quant}` : ''}</span>
              <span className={m.status === 'ready' ? 'text-ok' : m.status === 'error' ? 'text-danger' : 'text-soft'}>
                {m.status === 'downloading' ? `${pct ?? 0}%` : m.status}
              </span>
            </div>
            {m.status === 'downloading' && (
              <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-line">
                <div className="h-full bg-accent transition-all" style={{ width: `${pct ?? 0}%` }} />
              </div>
            )}
            <p className="mt-1 truncate text-faint" title={m.path}>
              {(m.size / 1e9).toFixed(1)} GB · {m.license || 'license: see repo'} · {m.path}
            </p>
            {m.error && <p className="mt-1 text-danger">{m.error}</p>}
            {m.note && <p className="mt-1 text-soft">{m.note}</p>}
            <div className="mt-1.5 flex items-center gap-2">
              <span className="flex-1" />
              <button onClick={() => remove(m)} className="rounded-lg border border-line px-2 py-0.5 hover:border-danger hover:text-danger">Remove</button>
            </div>
          </div>
        );
      })}
    </>
  );
}

// Autopilot pings your phone through the free ntfy app when it needs you
function PhonePings() {
  const [info, setInfo] = useState(null);
  const test = () => fetch('/api/butler/test-ping', { method: 'POST' }).then(r => r.json()).then(setInfo)
    .catch(() => setInfo({ sent: false }));
  const [bridge, setBridge] = useState(null);
  useEffect(() => {
    fetch('/api/bridge/status').then(r => r.json()).then(setBridge).catch(() => {});
  }, []);
  return (
    <>
      <h2 className="mb-2 mt-4 text-sm font-semibold">Butler's browser</h2>
      {bridge?.browser === 'chotuu' ? (
        <p className="text-xs text-soft">Using Chotuu's own Chrome window (set in data\butler.json).</p>
      ) : bridge?.connected ? (
        <p className="text-xs text-ok">✓ Your Chrome is connected. The Butler works in a "Chotuu" tab group there.</p>
      ) : (
        <p className="text-xs text-soft">Your Chrome isn't connected. In Chrome: <b>chrome://extensions</b> → Developer mode →
          <b> Load unpacked</b> → pick <span className="select-all font-mono">{bridge?.extension_folder || 'F:\\local_ai_system\\chrome_bridge'}</span></p>
      )}

      <Effects />

      <Automations />

      <Models />

      <h2 className="mb-2 mt-4 text-sm font-semibold">Phone pings (Autopilot)</h2>
      <p className="text-xs text-soft">Install the free <b>ntfy</b> app, tap <b>+</b>, and subscribe to the topic below.
        Pings only say "Chotuu needs you"; tap one to open Chotuu and answer.</p>
      <button onClick={test} className="mt-2 rounded-lg border border-line px-2 py-1 text-xs hover:border-accent">
        Show my topic + send a test ping
      </button>
      {info && (
        <p className="mt-2 select-all break-all rounded-lg bg-bg px-2 py-1 font-mono text-xs text-ink">
          {info.topic || '—'} {info.sent ? '✓ sent' : '✗ not sent (internet?)'}
        </p>
      )}
    </>
  );
}
