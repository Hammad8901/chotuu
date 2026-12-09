import React, { memo, useCallback, useEffect, useRef, useState } from 'react';
import MessageContent from './MessageContent';
import Chotuu from './Chotuu';
import Welcome from './Welcome';
import { API_BASE } from '../config';
import { onReading, readAloud, stopReading } from '../voice/voice';

const FILE_KINDS = { docx: 'Word', pdf: 'PDF', xlsx: 'Excel', pptx: 'PowerPoint' };
const FILE_SKILLS = new Set(Object.keys(FILE_KINDS)); // backend builds these automatically

async function postJson(path, body) {
  const res = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
  return data;
}

const openInChrome = (url) => postJson('/api/open-in-chrome', { url }).catch(() => window.open(url, '_blank'));


// ------------------------------------------------------------------ attachments of an assistant turn

function ImageGrid({ images, query }) {
  const [saved, setSaved] = useState({});
  const save = async (img, i) => {
    setSaved(s => ({ ...s, [i]: 'saving' }));
    try {
      const data = await postJson('/api/images/save', { url: img.image });
      setSaved(s => ({ ...s, [i]: 'done' }));
      window.location.href = `${API_BASE}${data.download}`;
    } catch {
      setSaved(s => ({ ...s, [i]: 'error' }));
    }
  };
  if (!images.length) return null;
  return (
    <div className="mb-3">
      <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
        {images.map((img, i) => (
          <figure key={img.image} className="group relative overflow-hidden rounded-lg bg-surface">
            <a href={img.image} target="_blank" rel="noopener noreferrer" title={img.title}>
              <img src={img.thumbnail} alt={img.title} loading="lazy" referrerPolicy="no-referrer"
                className="h-32 w-full object-cover transition duration-300 group-hover:scale-105" />
            </a>
            <figcaption className="absolute inset-x-0 bottom-0 flex items-center justify-between gap-1 bg-black/65 px-2 py-1 opacity-0 transition group-hover:opacity-100 group-focus-within:opacity-100">
              <span className="truncate text-[10px] text-white/80">{img.width}×{img.height}</span>
              <button onClick={() => save(img, i)} className="rounded bg-white/90 px-2 py-0.5 text-[11px] font-medium text-black">
                {saved[i] === 'saving' ? 'Saving…' : saved[i] === 'error' ? 'Retry' : saved[i] ? 'Saved' : 'Save'}
              </button>
            </figcaption>
          </figure>
        ))}
      </div>
      <button onClick={() => openInChrome(`https://www.google.com/search?tbm=isch&q=${encodeURIComponent(query || '')}`)}
        className="mt-2 text-xs text-accent hover:underline">
        Open this search in Chrome
      </button>
    </div>
  );
}

const toolBtn = 'rounded-lg border border-line px-3 py-1.5 text-xs text-ink hover:border-accent disabled:opacity-50';

function GeneratedImages({ result, onSend, onEdit, busy }) {
  const [big, setBig] = useState({}); // file -> {state, download, width, height, seconds}
  if (!result?.files?.length) return null;
  const isEdit = result.aspect === 'edit';

  const upscale = async (file) => {
    setBig(b => ({ ...b, [file]: { state: 'working' } }));
    try {
      const data = await postJson('/api/images/upscale', { file, factor: 2 });
      setBig(b => ({ ...b, [file]: { state: 'done', ...data } }));
    } catch (e) {
      setBig(b => ({ ...b, [file]: { state: 'error', error: e.message } }));
    }
  };

  return (
    <div className="mb-3 space-y-2">
      {result.files.map((name, i) => {
        const up = big[name];
        return (
          <div key={name} className="space-y-2">
            <a href={up?.download || result.downloads[i]} target="_blank" rel="noopener noreferrer" className="block">
              <img src={up?.download || result.downloads[i]} alt={result.prompt} className="max-h-[70vh] w-auto max-w-full rounded-xl shadow-lg" />
            </a>
            <div className="flex flex-wrap items-center gap-2">
              <a href={up?.download || result.downloads[i]} download className="rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-onaccent hover:opacity-90">
                Download{up?.state === 'done' ? ` ${up.width}×${up.height}` : ''}
              </a>
              <button disabled={busy} onClick={() => onEdit({ file: name, url: result.downloads[i] })} className={toolBtn}
                title="Describe a change and Chotuu edits this picture">
                ✏️ Edit this
              </button>
              {!up || up.state === 'error' ? (
                <button disabled={busy} onClick={() => upscale(name)} className={toolBtn} title={up?.error || 'Real-ESRGAN, on your GPU'}>
                  {up?.state === 'error' ? 'Upscale failed — retry' : '⤢ Upscale 2×'}
                </button>
              ) : up.state === 'working' ? (
                <span className="animate-pulse text-xs text-soft">Upscaling…</span>
              ) : (
                <span className="text-xs text-soft">Upscaled to {up.width}×{up.height} in {up.seconds}s</span>
              )}
            </div>
          </div>
        );
      })}
      <div className="flex flex-wrap items-center gap-2">
        {!isEdit && (
          <button disabled={busy} onClick={() => onSend(`/imagine ${result.prompt}`)} className={toolBtn}>
            Draw another version
          </button>
        )}
        <span className="text-[11px] text-faint">{result.engine ? `${result.engine}, ` : ''}{result.width}×{result.height}, {result.seconds}s on your GPU</span>
      </div>
      <details className="text-xs text-soft">
        <summary className="cursor-pointer select-none hover:text-ink">{isEdit ? 'Edit instruction' : 'Prompt used'}</summary>
        <p className="mt-1">{result.prompt}</p>
      </details>
    </div>
  );
}

function ReadAloudButton({ text, id }) {
  const [reading, setReading] = useState(null);
  useEffect(() => onReading(setReading), []);
  const active = reading === id;
  if (!text) return null;
  return (
    <button onClick={() => (active ? stopReading() : readAloud(text, id))}
      className={`mt-1.5 flex items-center gap-1 text-xs transition ${active ? 'text-accent' : 'text-faint hover:text-ink'}`}
      aria-label={active ? 'Stop reading' : 'Read this reply aloud'}>
      {active ? '■ Stop reading' : '🔊 Read aloud'}
    </button>
  );
}

function Sources({ sources }) {
  if (!sources?.length) return null;
  return (
    <div className="mt-3 border-t border-line pt-2">
      <div className="mb-1.5 text-xs text-faint">Sources</div>
      <ol className="flex flex-wrap gap-1.5">
        {sources.map((s, i) => (
          <li key={s.url}>
            <button onClick={() => openInChrome(s.url)} title={s.url}
              className="max-w-[16rem] truncate rounded-md border border-line px-2 py-0.5 text-xs text-soft hover:border-accent hover:text-ink">
              [{i + 1}] {s.title || new URL(s.url).hostname}
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}

function FileCard({ result, onSend }) {
  if (result.blocked) {
    return (
      <p className="mt-3 rounded-xl border border-accent2/50 bg-accent2/10 p-3 text-sm text-ink">
        Not run automatically: this code {result.reason}, which is outside the safe list. Read it above and press Run if you trust it.
      </p>
    );
  }
  if (!result.success) {
    return (
      <div className="mt-3 rounded-xl border border-danger/40 bg-danger/10 p-3 text-sm">
        <div className="mb-1 font-semibold text-danger">Couldn’t build the file after {result.attempts} attempts</div>
        <pre className="max-h-32 overflow-auto whitespace-pre-wrap font-mono text-xs text-danger">{result.stderr?.trim().split('\n').slice(-4).join('\n')}</pre>
        <button onClick={() => onSend(`That code failed when I ran it. Fix it and give me the complete corrected code:\n\n${result.stderr || ''}`)}
          className="mt-2 rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-onaccent">Try again</button>
      </div>
    );
  }
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      {result.files.map((name, i) => {
        const ext = name.split('.').pop().toLowerCase();
        return (
          <a key={name} href={`${API_BASE}${result.downloads[i]}`} download
            className="group flex items-center gap-3 rounded-xl border border-line bg-surface px-4 py-3 transition hover:border-accent">
            <span className="grid h-10 w-9 place-items-center rounded-md bg-accent text-[10px] font-bold uppercase text-onaccent">{ext}</span>
            <span>
              <span className="block text-sm font-semibold text-ink">{name}</span>
              <span className="block text-xs text-soft group-hover:text-accent">{FILE_KINDS[ext] || 'File'} ready — download</span>
            </span>
          </a>
        );
      })}
    </div>
  );
}

function CodeContext({ context }) {
  if (!context?.files?.length) return null;
  return (
    <div className="mt-3 border-t border-line pt-2">
      <div className="mb-1.5 text-xs text-faint">From {context.codebase || 'your code'}</div>
      <div className="flex flex-wrap gap-1.5">
        {context.files.map((f, i) => (typeof f === 'string' ? <span key={i} className="text-xs text-faint">{f}</span> : (
          <a key={`${f.path}:${f.line}`} href={`vscode://file/${f.abs}:${f.line}`} title="Open in VS Code"
            className="rounded-md border border-line px-2 py-0.5 font-mono text-[11px] text-soft hover:border-accent hover:text-ink">
            {f.path}:{f.line}{f.symbol ? ` ${f.symbol}` : ''}
          </a>
        )))}
      </div>
    </div>
  );
}

// Clips made by the clipper: vertical players side by side, each with a download button
function VideoGrid({ videos }) {
  if (!videos?.length) return null;
  return (
    <div className="mb-3 flex gap-3 overflow-x-auto pb-1">
      {videos.map(v => (
        <figure key={v.file} className="w-44 shrink-0 md:w-52">
          <video src={v.url} controls preload="metadata" playsInline
            className="aspect-[9/16] w-full rounded-xl bg-black object-cover shadow-lg" />
          <figcaption className="mt-1 flex items-center justify-between gap-2 text-[11px] text-soft">
            <span className="truncate" title={v.title}>{v.streamer ? `${v.streamer} · ` : ''}{v.title}</span>
            <a href={v.url} download className="shrink-0 rounded-md border border-line px-1.5 py-0.5 hover:border-accent hover:text-ink">Save</a>
          </figcaption>
        </figure>
      ))}
    </div>
  );
}

// ------------------------------------------------------------------ butler (Phase 5)

const STEP_ICON = { running: '⏳', done: '✓', error: '✗', denied: '⊘' };
const STEP_COLOR = { running: 'text-soft', done: 'text-ok', error: 'text-danger', denied: 'text-faint' };

// The actions the Butler took, newest last; long lists fold so the reply stays readable
function ButlerSteps({ steps, done }) {
  const [open, setOpen] = useState(false);
  if (!steps?.length) return null;
  const shown = open || !done ? steps.slice(-12) : steps.slice(-3);
  return (
    <div className="mb-2 rounded-xl border border-line bg-surface/70 px-3 py-2 text-xs">
      <button type="button" onClick={() => setOpen(o => !o)} className="mb-1 font-semibold text-soft hover:text-ink">
        🤵 {steps.length} step{steps.length === 1 ? '' : 's'} {done && steps.length > 3 ? (open ? '· show less' : '· show more') : ''}
      </button>
      <ol className="space-y-0.5">
        {shown.map(s => (
          <li key={s.id} className="flex gap-2" title={s.result || ''}>
            <span className={`w-3 shrink-0 ${STEP_COLOR[s.state] || 'text-soft'} ${s.state === 'running' ? 'animate-pulse' : ''}`}>
              {STEP_ICON[s.state] || '•'}
            </span>
            <span className={`min-w-0 break-words ${s.state === 'denied' ? 'line-through text-faint' : 'text-ink'}`}>{s.title}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

// Autopilot's one card before it goes unattended: the plan, what it may do alone, and any open questions
function PermissionsCard({ ask, onReply }) {
  const card = ask.card || {};
  const [grants, setGrants] = useState(() => (card.permissions || []).filter(p => p.checked).map(p => p.id));
  const [answers, setAnswers] = useState(() => (card.questions || []).map(() => ''));
  const toggle = (id) => setGrants(g => (g.includes(id) ? g.filter(x => x !== id) : [...g, id]));
  const btn = 'rounded-lg px-3 py-1.5 text-sm font-semibold transition';
  return (
    <div className="my-2 rounded-xl border-2 border-accent bg-accent/10 p-3" role="dialog" aria-label={ask.title}>
      <p className="text-sm font-semibold text-ink">🛫 {ask.title}</p>
      <p className="mt-1 text-xs text-soft">Set this once, then Chotuu works alone, even overnight. Anything not ticked
        pings your phone instead, and is skipped if you don't answer within 30 minutes.</p>
      {card.plan?.length > 0 && (
        <ol className="mt-2 list-decimal space-y-0.5 pl-5 text-sm text-ink">
          {card.plan.map((s, i) => <li key={i}>{s}</li>)}
        </ol>
      )}
      <fieldset className="mt-3 space-y-1.5">
        <legend className="mb-1 text-xs font-semibold text-soft">Allowed without asking</legend>
        {(card.permissions || []).map(p => (
          <label key={p.id} className="flex cursor-pointer items-start gap-2 text-sm text-ink">
            <input type="checkbox" checked={grants.includes(p.id)} onChange={() => toggle(p.id)}
              className="mt-0.5 h-4 w-4 rounded border-line text-accent focus:ring-accent" />
            <span>{p.label}{p.suggested && <span className="ml-1 text-xs text-accent">(this task needs it)</span>}</span>
          </label>
        ))}
        <p className="pt-1 text-xs text-faint">🔒 {card.never}</p>
      </fieldset>
      {card.questions?.length > 0 && (
        <div className="mt-3 space-y-2">
          <p className="text-xs font-semibold text-soft">Answer now so it doesn't have to wake you</p>
          {card.questions.map((q, i) => (
            <label key={i} className="block text-sm text-ink">{q}
              <input value={answers[i]} onChange={e => setAnswers(a => a.map((x, j) => (j === i ? e.target.value : x)))}
                className="mt-1 w-full rounded-lg border-line bg-bg px-3 py-1.5 text-sm text-ink focus:border-accent focus:ring-accent" />
            </label>
          ))}
        </div>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" onClick={() => onReply(ask.id, true, JSON.stringify({ grants, answers }))}
          className={`${btn} bg-accent text-onaccent hover:opacity-90`}>{card.button || 'Start Autopilot'}</button>
        <button type="button" onClick={() => onReply(ask.id, false)} className={`${btn} border border-line text-soft`}>Cancel</button>
      </div>
    </div>
  );
}

// Approval ("Allow / Deny") or question card; the Butler waits until you answer (or press Stop)
export function ButlerAsk({ ask, onReply }) {
  const [answer, setAnswer] = useState('');
  const inputRef = useRef(null);
  useEffect(() => { if (ask.kind === 'question') inputRef.current?.focus(); }, [ask.kind]);
  const btn = 'rounded-lg px-3 py-1.5 text-sm font-semibold transition disabled:opacity-40';
  if (ask.kind === 'permissions') return <PermissionsCard ask={ask} onReply={onReply} />;
  return (
    <div className="my-2 rounded-xl border-2 border-accent bg-accent/10 p-3" role="alertdialog" aria-label={ask.title}>
      <p className="text-sm font-semibold text-ink">{ask.kind === 'approve' ? '✋ Allow this?' : '💬 ' + ask.title}</p>
      {ask.kind === 'approve' && <p className="mt-1 break-words text-sm text-ink">{ask.title}</p>}
      <p className="mt-1 whitespace-pre-wrap break-words text-sm text-soft">{ask.detail}</p>
      {ask.kind === 'question' ? (
        <form className="mt-2 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (answer.trim()) onReply(ask.id, true, answer); }}>
          <input ref={inputRef} value={answer} onChange={e => setAnswer(e.target.value)} placeholder="Your answer…"
            className="min-w-0 flex-1 rounded-lg border-line bg-bg px-3 py-1.5 text-sm text-ink focus:border-accent focus:ring-accent" />
          <button type="submit" disabled={!answer.trim()} className={`${btn} bg-accent text-onaccent`}>Send</button>
          <button type="button" onClick={() => onReply(ask.id, false)} className={`${btn} border border-line text-soft`}>Skip</button>
        </form>
      ) : (
        <div className="mt-2 flex flex-wrap gap-2">
          <button type="button" onClick={() => onReply(ask.id, true)} className={`${btn} bg-accent text-onaccent`}>Allow</button>
          <button type="button" onClick={() => onReply(ask.id, 'all')} className={`${btn} border border-accent text-ink`}
            title="Allow this and every other step of this task without asking">Allow all for this task</button>
          <button type="button" onClick={() => onReply(ask.id, false)} className={`${btn} border border-line text-soft`}>Deny</button>
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ messages

const UserMessage = memo(function UserMessage({ msg }) {
  return (
    <div className="msg-in msg-in-user flex justify-end">
      <div className="bubble-user max-w-[85%] rounded-2xl rounded-br-md bg-user px-4 py-2.5 text-onuser md:max-w-[70%]">
        {msg.previews?.length > 0 && (
          <div className="mb-1.5 flex flex-wrap gap-1.5">
            {msg.previews.map(src => <img key={src} src={src} alt="" className="h-20 w-auto rounded-lg object-cover" />)}
          </div>
        )}
        {msg.attachments?.length > 0 && (
          <div className="mb-1.5 flex flex-wrap gap-1.5">
            {msg.attachments.map(name => (
              <span key={name} className="rounded-md bg-onuser/10 px-2 py-0.5 text-xs">{name}</span>
            ))}
          </div>
        )}
        <p className="whitespace-pre-wrap text-[15px] leading-relaxed">{msg.content}</p>
      </div>
    </div>
  );
});

const AssistantMessage = memo(function AssistantMessage({ msg, onSend, onEdit, busy, id, onButlerReply }) {
  const usesFileSkill = msg.skills?.some(s => FILE_SKILLS.has(s)) && !msg.fileResult?.blocked;
  return (
    <article className="msg-in" data-done={String(!!msg.done || msg.type === 'error')}>
      <header className="mb-1 flex items-baseline gap-2 text-xs">
        <span className="chotuu-name font-display text-base font-bold">Chotuu</span>
        {msg.skills?.length > 0 && <span className="text-faint">using {msg.skills.join(', ')}</span>}
      </header>

      {msg.images && <ImageGrid images={msg.images} query={msg.imageQuery} />}
      {msg.generated && <GeneratedImages result={msg.generated} onSend={onSend} onEdit={onEdit} busy={busy} />}
      <ButlerSteps steps={msg.butler} done={msg.done} />
      <VideoGrid videos={msg.videos} />
      {msg.butlerAsk && onButlerReply && <ButlerAsk key={msg.butlerAsk.id} ask={msg.butlerAsk} onReply={onButlerReply} />}

      {msg.type === 'error' ? (
        <p className="rounded-xl border border-danger/40 bg-danger/10 px-3 py-2 text-sm text-danger">{msg.content}</p>
      ) : !msg.content && msg.butler?.length && !msg.done ? null : !msg.content ? (
        <p className="flex items-center text-sm text-soft">{msg.stopped ? 'Stopped.' : <><span className="think-dot" /><span className="think-dot" /><span className="think-dot" /><span className="ml-2 text-shimmer font-medium">Thinking…</span></>}</p>
      ) : (
        <MessageContent content={msg.content} skills={msg.skills} onSend={onSend} collapseCode={usesFileSkill} />
      )}

      {msg.status && (
        <p className="mt-2 flex items-center gap-2 text-sm text-soft">
          <span className="inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-accent border-t-transparent" />
          {msg.status}
        </p>
      )}
      {msg.stopped && msg.content && <p className="mt-1 text-xs text-faint">Stopped.</p>}
      {msg.fileResult && <FileCard result={msg.fileResult} onSend={onSend} />}
      <Sources sources={msg.sources} />
      <CodeContext context={msg.context} />
      {msg.done && !msg.generated && msg.type !== 'error' && <ReadAloudButton text={msg.content} id={id} />}
      {msg.done && (msg.model || msg.generated?.engine) && (
        <p className="mt-1 text-[10px] text-faint" title="The model that produced this reply">
          {msg.generated?.engine ? `🎨 ${msg.generated.engine}` : `🧠 ${msg.model}`}
        </p>
      )}
    </article>
  );
});

// ------------------------------------------------------------------ panel

export default function ChatPanel({ messages, onSendMessage, onStop, onButlerReply, isConnected, isBusy, codebaseName, pulse }) {
  const [input, setInput] = useState('');
  const [focused, setFocused] = useState(false);
  const [skills, setSkills] = useState([]);
  const [pickerIndex, setPickerIndex] = useState(0);
  const [attachments, setAttachments] = useState([]);
  const [editTarget, setEditTarget] = useState(null); // {file, url} of a picture picked with "Edit this"
  const endRef = useRef(null);
  const textareaRef = useRef(null);
  const fileInputRef = useRef(null);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }); }, [messages]);

  useEffect(() => {
    if (!isConnected) return;
    fetch(`${API_BASE}/api/skills`).then(r => r.json()).then(d => setSkills(d.skills || [])).catch(() => setSkills([]));
  }, [isConnected]);

  const slashMatch = input.match(/^\/([\w-]*)$/);
  const commands = [
    { name: 'imagine', description: 'Draw an image on your GPU — /imagine a cat astronaut' },
    { name: 'edit', description: 'Edit the last picture (or one you attach) — /edit make it night time' },
    { name: 'do', description: 'Butler does it itself: Chrome, files, git, Shorts clips — /do make 3 clips from <video link>' },
    { name: 'report', description: 'Written report: live progress while a job runs, or the last finished one — /report' },
    { name: 'automate', description: 'Add a scheduled task in plain words — /automate every weekday at 6pm check my YouTube stats' },
    { name: 'addmodel', description: 'Add an image or language model from a link or words — /addmodel https://huggingface.co/…' },
    { name: 'channel', description: 'How the YouTube channel is doing, with monetization progress — /channel' },
    { name: 'wallpapers', description: 'Download 4K wallpapers into your Pictures folder — /wallpapers 60' },
    { name: 'promo', description: 'Ready-to-paste share posts for your newest Shorts — /promo' },
    { name: 'auto', description: 'Autopilot: set permissions once, then it works alone (overnight) — /auto apply to 20 ML jobs' },
    ...skills,
  ];
  const pickerItems = slashMatch ? commands.filter(s => s.name.startsWith(slashMatch[1].toLowerCase())).slice(0, 8) : [];
  useEffect(() => setPickerIndex(0), [input]);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`;
  }, [input]);

  // Stable function identities (they read the latest state through a ref), so finished messages don't
  // re-render for every new word of the reply being written
  const sendImpl = useRef(null);
  sendImpl.current = (text, files = [], editSource = null) =>
    (text.trim() && isConnected && !isBusy ? onSendMessage(text, files, editSource) : false);
  const send = useCallback((...args) => sendImpl.current(...args), []);

  const pickForEdit = useCallback((target) => {
    setEditTarget(target);
    textareaRef.current?.focus();
  }, []);

  const submit = () => {
    if (pickerItems.length) {
      setInput(`/${pickerItems[pickerIndex].name} `);
      return;
    }
    const ready = attachments.filter(a => a.id);
    const onlyPictures = ready.length > 0 && ready.every(a => a.kind === 'image');
    const text = input.trim() || (onlyPictures || editTarget
      ? 'Enhance this picture: better lighting, sharper detail and richer colours; keep everything else the same.'
      : ready.length ? 'Summarize the attached file.' : '');
    if (send(text, ready, editTarget)) {
      setInput('');
      setAttachments([]);
      setEditTarget(null);
    }
  };

  const handleFiles = async (fileList) => {
    for (const file of Array.from(fileList)) {
      const key = `${file.name}-${Date.now()}-${Math.random()}`;
      setAttachments(a => [...a, { key, name: file.name, uploading: true }]);
      try {
        const b64 = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
          reader.onerror = () => reject(new Error('Could not read file'));
          reader.readAsDataURL(file);
        });
        const data = await postJson('/api/upload', { name: file.name, data: b64 });
        setAttachments(a => a.map(x => (x.key === key ? { ...x, ...data, uploading: false } : x)));
      } catch (e) {
        setAttachments(a => a.map(x => (x.key === key ? { ...x, uploading: false, error: e.message } : x)));
      }
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
      return;
    }
    if (!pickerItems.length) return;
    if (e.key === 'ArrowDown') { e.preventDefault(); setPickerIndex(i => (i + 1) % pickerItems.length); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setPickerIndex(i => (i - 1 + pickerItems.length) % pickerItems.length); }
    else if (e.key === 'Escape') setInput('');
  };

  // Chotuu's mood follows the conversation
  const last = messages[messages.length - 1];
  let mood = 'idle';
  if (!isConnected) mood = 'sleep';
  else if (pulse) mood = pulse;
  else if (isBusy) mood = last?.role === 'assistant' && last.content && !last.status ? 'speaking' : 'thinking';
  else if (focused && input.trim()) mood = 'listening';

  return (
    <div className="stage flex min-h-0 flex-1 flex-col">
      <div className="flex-1 overflow-y-auto">
        {messages.length === 0 ? (
          <Welcome onSend={send} onOpen={openInChrome} disabled={!isConnected || isBusy}>
            <Chotuu mood={mood} size={150} />
          </Welcome>
        ) : (
          <div className="reading mx-auto my-4 max-w-3xl space-y-7 rounded-3xl px-4 py-8 md:px-8">
            {messages.map((msg, idx) => (msg.role === 'user'
              ? <UserMessage key={idx} msg={msg} />
              : <AssistantMessage key={idx} id={`msg-${idx}`} msg={msg} onSend={send} onEdit={pickForEdit} busy={isBusy}
                onButlerReply={idx === messages.length - 1 ? onButlerReply : null} />))}
            <div ref={endRef} />
          </div>
        )}
      </div>

      {/* composer, with Chotuu sitting beside it */}
      <div className="px-3 pb-4 pt-2 md:px-6">
        <div className="relative mx-auto flex max-w-3xl items-end gap-3">
          {messages.length > 0 && <Chotuu mood={mood} size={68} className="mb-1 hidden sm:block" />}

          <div className="relative min-w-0 flex-1">
            {pickerItems.length > 0 && (
              <div className="absolute inset-x-0 bottom-full z-20 mb-2 overflow-hidden rounded-xl border border-line bg-surface shadow-xl" role="listbox">
                {pickerItems.map((s, i) => (
                  <button key={s.name} type="button" role="option" aria-selected={i === pickerIndex}
                    onMouseDown={(e) => { e.preventDefault(); setInput(`/${s.name} `); }}
                    className={`w-full px-4 py-2 text-left ${i === pickerIndex ? 'bg-accent/15' : 'hover:bg-bg'}`}>
                    <div className="font-mono text-sm text-accent">/{s.name}</div>
                    <div className="truncate text-xs text-soft">{s.description}</div>
                  </button>
                ))}
              </div>
            )}

            <form
              onSubmit={(e) => { e.preventDefault(); submit(); }}
              className={`composer glass relative rounded-2xl ${focused ? 'focused' : ''}`}
            >
              <span aria-hidden="true" className={`glow-ring ${focused || input ? 'on' : ''} ${isBusy ? 'busy' : ''}`} />
              {editTarget && (
                <div className="flex items-center gap-2 px-3 pt-3 text-xs text-soft">
                  <img src={editTarget.url} alt="" className="h-12 w-12 rounded-lg object-cover ring-1 ring-accent" />
                  <span className="flex-1">Editing this picture — describe the change</span>
                  <button type="button" aria-label="Cancel edit" onClick={() => setEditTarget(null)} className="text-faint hover:text-ink">✕</button>
                </div>
              )}
              {attachments.length > 0 && (
                <div className="flex flex-wrap gap-1.5 px-3 pt-3">
                  {attachments.map(a => (
                    <span key={a.key} title={a.error || (a.chars ? `${a.chars.toLocaleString()} characters read` : '')}
                      className={`flex items-center gap-1.5 rounded-lg border px-2 py-1 text-xs ${a.error ? 'border-danger/50 text-danger' : a.uploading ? 'animate-pulse border-line text-soft' : 'border-accent/50 text-ink'}`}>
                      {a.url && <img src={a.url} alt="" className="h-8 w-8 rounded object-cover" />}
                      {a.name}{a.uploading ? ' — reading…' : a.error ? ` — ${a.error}` : ''}
                      <button type="button" aria-label={`Remove ${a.name}`} onClick={() => setAttachments(x => x.filter(y => y.key !== a.key))} className="text-faint hover:text-ink">✕</button>
                    </span>
                  ))}
                </div>
              )}

              <textarea
                ref={textareaRef}
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                onFocus={() => setFocused(true)}
                onBlur={() => setFocused(false)}
                disabled={!isConnected}
                aria-label="Message Chotuu"
                placeholder={!isConnected ? 'Waiting for Chotuu to wake up…' : codebaseName ? `Ask about ${codebaseName}…` : 'Message Chotuu…'}
                className="block w-full resize-none border-0 bg-transparent px-4 pb-1 pt-3 text-[15px] leading-6 text-ink placeholder:text-faint focus:ring-0 disabled:opacity-60"
              />

              <div className="flex items-center gap-2 px-2 pb-2">
                <input ref={fileInputRef} type="file" multiple className="hidden"
                  accept=".png,.jpg,.jpeg,.webp,.bmp,.pdf,.docx,.xlsx,.pptx,.txt,.md,.csv,.json,.py,.js,.jsx,.ts,.tsx,.html,.css,.sql,.java,.dart,.yaml,.yml,.xml,.log"
                  onChange={(e) => { handleFiles(e.target.files); e.target.value = ''; }} />
                <button type="button" onClick={() => fileInputRef.current?.click()} disabled={!isConnected}
                  title="Attach a picture to edit, or PDF, Word, Excel, PowerPoint, text or code" aria-label="Attach files"
                  className="grid h-9 w-9 place-items-center rounded-lg text-soft transition hover:bg-bg hover:text-ink disabled:opacity-40">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M21.4 11.1 12.2 20.3a6 6 0 0 1-8.5-8.5l9.2-9.2a4 4 0 0 1 5.7 5.7l-9.2 9.2a2 2 0 0 1-2.8-2.8l8.5-8.5" />
                  </svg>
                </button>
                <span className="hidden flex-1 truncate text-xs text-faint sm:block">
                  {codebaseName ? `Answering from ${codebaseName}` : 'Enter to send, Shift+Enter for a new line'}
                </span>
                <span className="flex-1 sm:hidden" />
                {isBusy ? (
                  <button type="button" onClick={onStop} className="btn-lift h-9 rounded-xl border border-danger/60 px-4 text-sm font-medium text-danger hover:bg-danger/10">
                    Stop
                  </button>
                ) : (
                  <button type="submit"
                    disabled={!isConnected || attachments.some(a => a.uploading) || (!input.trim() && !attachments.some(a => a.id) && !editTarget)}
                    className="btn-primary h-9 rounded-xl px-5 text-sm font-semibold text-onaccent disabled:opacity-40">
                    Send
                  </button>
                )}
              </div>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}
