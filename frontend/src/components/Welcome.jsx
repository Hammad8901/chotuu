import React, { useEffect, useMemo, useState } from 'react';
import { API_BASE } from '../config';

// ------------------------------------------------------------------ fresh greeting
// A different greeting each time (never the same one twice in a row), fitted to the time of day and the day.

const pick = (arr) => arr[Math.floor(Math.random() * arr.length)];

const HEADLINES = {
  late: ['Still up, {name}?', 'Raat ke {t}, {name}.', 'Night owl mode, {name}.', 'Salaam, {name}.'],
  morning: ['Subah bakhair, {name}.', 'Good morning, {name}.', 'Salaam, {name}.', 'Rise and build, {name}.'],
  afternoon: ['Salaam, {name}.', 'Afternoon, {name}.', 'Welcome back, {name}.', 'Kya scene hai, {name}?'],
  evening: ['Good evening, {name}.', 'Shaam bakhair, {name}.', 'Welcome back, {name}.', 'Salaam, {name}.'],
  night: ['Salaam, {name}.', 'Evening shift, {name}.', 'Welcome back, {name}.', 'Kya haal hai, {name}?'],
};
const LINES = {
  late: ['Late one. I’m here — what are we fixing?', 'Everyone’s asleep. Perfect time to ship something.',
    'Quiet hours. Want me to run something on Autopilot while you sleep?', 'Chai, or straight to the bug?'],
  morning: ['Chai’s on. What are we building today?', 'Fresh start. What’s first?',
    'Morning brain is the best brain. Point me at something hard.', 'New day, clean slate. What’s the plan?'],
  afternoon: ['What’s next on the list?', 'Post-lunch slump? Give me the boring parts.',
    'Halfway through the day. What can I take off your plate?', 'Ready when you are.'],
  evening: ['Evening shift. What needs doing?', 'Wrapping up the day, or just getting started?',
    'Tell me what’s left and I’ll help you close it out.', 'One more thing before dinner?'],
  night: ['Quiet hours are good for deep work. Go ahead.', 'Night mode. What are we cooking?',
    'Want to hand me something to finish overnight?', 'Deep work time. I’m listening.'],
};
const FRIDAY = ['Jumma Mubarak, {name}.'];

function bucket(h) {
  return h < 5 ? 'late' : h < 12 ? 'morning' : h < 17 ? 'afternoon' : h < 21 ? 'evening' : 'night';
}

export function freshGreeting() {
  const now = new Date();
  const b = bucket(now.getHours());
  const t = now.getHours() < 5 ? `${now.getHours() || 12} baj gaye` : '';
  const last = localStorage.getItem('chotuu.lastGreeting') || '';
  let headline, line;
  for (let i = 0; i < 8; i++) { // avoid repeating the previous greeting
    const heads = now.getDay() === 5 && b !== 'late' ? [...HEADLINES[b], ...FRIDAY, ...FRIDAY] : HEADLINES[b];
    headline = pick(heads).replace('{t}', t).replace(/\{name\}/g, localStorage.getItem('chotuu.name') || 'friend');
    line = pick(LINES[b]);
    if (`${headline}|${line}` !== last) break;
  }
  localStorage.setItem('chotuu.lastGreeting', `${headline}|${line}`);
  return { headline, line };
}

// ------------------------------------------------------------------ AI news
const TABS = [
  { id: 'ollama', label: 'New local models' },
  { id: 'huggingface', label: 'Trending open models' },
  { id: 'news', label: 'AI news' },
];

function ago(iso) {
  if (!iso) return '';
  const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  return m < 60 ? `${Math.max(1, m)} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`;
}

export function NewsFeed({ onSend, onOpen, disabled, onNews }) {
  const [data, setData] = useState(null);
  const [tab, setTab] = useState('ollama');
  const [all, setAll] = useState(false);

  useEffect(() => {
    let alive = true;
    let timer;
    const load = () => fetch(`${API_BASE}/api/news`).then(r => r.json()).then(d => {
      if (!alive) return;
      setData(d);
      onNews?.(d);
      const empty = !d.ollama?.length && !d.news?.length;
      if (d.refreshing && empty) timer = setTimeout(load, 6000); // first fetch ever: poll until it lands
    }).catch(() => {});
    load();
    return () => { alive = false; clearTimeout(timer); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const items = data?.[tab] || [];
  const shown = all ? items : items.slice(0, 5);
  const act = 'rounded-md px-2 py-0.5 text-[11px] text-soft transition hover:bg-accent/15 hover:text-ink disabled:opacity-40';
  const ask = (name, url) => onSend(`Tell me about the ${name} model (${url}): what is it good at, how does it compare to my `
    + 'current models, and is it worth running on my PC (RTX 5070 12 GB, 32 GB RAM)?');

  return (
    <section aria-label="Today in AI"
      data-light className="glass mt-10 w-full rounded-3xl p-2">
      <div className="flex items-center gap-1 border-b border-line/60 px-2 pb-2 pt-1">
        <span className="mr-2 text-xs font-semibold uppercase tracking-wider text-faint">Today in AI</span>
        {TABS.map(t => (
          <button key={t.id} onClick={() => { setTab(t.id); setAll(false); }} aria-pressed={tab === t.id}
            className={`rounded-full px-3 py-1 text-xs transition ${tab === t.id ? 'bg-accent text-onaccent' : 'text-soft hover:text-ink'}`}>
            {t.label}
          </button>
        ))}
        <span className="ml-auto hidden text-[11px] text-faint sm:inline">
          {data?.refreshing ? 'updating…' : data?.updated ? ago(data.updated) : ''}
        </span>
      </div>

      {!data ? <p className="px-3 py-4 text-sm text-faint">Loading…</p>
        : !items.length ? <p className="px-3 py-4 text-sm text-faint">{data.refreshing ? 'Fetching the latest…' : 'Nothing to show right now (offline?)'}</p>
          : (
            <ul className="space-y-0.5 pt-1">
              {tab === 'news' ? shown.map(n => (
                <li key={n.url} className="group flex items-center gap-3 rounded-xl px-3 py-2.5 transition duration-200 hover:translate-x-1 hover:bg-accent/10">
                  <div className="min-w-0 flex-1">
                    <button onClick={() => onOpen(n.url)} className="block w-full truncate text-left text-[14px] text-ink hover:underline">{n.title}</button>
                    <p className="mt-0.5 text-[11px] text-faint">▲ {n.points} · {n.comments} comments · {ago(n.when)}</p>
                  </div>
                  <button disabled={disabled} className={`${act} opacity-100 md:opacity-0 md:group-hover:opacity-100`}
                    onClick={() => onSend(`Read this and tell me what matters for me in 4 bullets: ${n.url}`)}>Summarise</button>
                </li>
              )) : shown.map(m => (
                <li key={m.name} className="group flex items-center gap-3 rounded-xl px-3 py-2.5 transition duration-200 hover:translate-x-1 hover:bg-accent/10">
                  <span className={`h-2 w-2 shrink-0 rounded-full ${DOT[m.fit?.level] || DOT.unknown}`} title={m.fit?.label} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-baseline gap-2">
                      <button onClick={() => onOpen(m.url)} className="truncate font-mono text-[13px] font-semibold text-ink hover:underline">{m.name}</button>
                      <span className="shrink-0 text-[11px] text-faint">{m.updated || m.created}</span>
                    </div>
                    <p className="truncate text-[12px] text-soft" title={m.desc || m.fit?.label}>
                      {m.fit?.label}{m.desc ? ` · ${m.desc}` : m.task && m.task !== 'model' ? ` · ${m.task}` : ''}
                    </p>
                  </div>
                  <div className="flex shrink-0 gap-1 opacity-100 md:opacity-0 md:group-hover:opacity-100">
                    <button disabled={disabled} className={act} onClick={() => ask(m.name, m.url)}>Worth it?</button>
                    {m.pull && ['great', 'good'].includes(m.fit?.level) && (
                      <button disabled={disabled} className={act} title="The Butler downloads it into Ollama (asks you first)"
                        onClick={() => onSend(`/do run the command: ${m.pull}`)}>Get</button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
      {items.length > 5 && (
        <button onClick={() => setAll(a => !a)} className="w-full rounded-b-xl py-1.5 text-[11px] text-faint hover:text-ink">
          {all ? 'Show less' : `Show ${items.length - 5} more`}
        </button>
      )}
    </section>
  );
}

const DOT = { great: 'bg-ok', good: 'bg-accent', slow: 'bg-faint', no: 'bg-danger', unknown: 'bg-line' };

// The welcome screen: Chotuu in a glowing halo, a flowing gradient greeting, and today's AI news. Everything rises in.
export default function Welcome({ onSend, onOpen, disabled, children }) {
  const greet = useMemo(() => freshGreeting(), []);
  const [newCount, setNewCount] = useState(0);
  const line = newCount > 0
    ? `${newCount} new local model${newCount === 1 ? '' : 's'} since last time. Have a look below.`
    : greet.line;
  return (
    <div className="hero mx-auto flex min-h-full max-w-2xl flex-col items-start justify-center px-6 py-16 md:px-8">
      <div className="rise halo mb-2" style={{ '--i': 0 }}>
        <span className="orbit" aria-hidden="true" />
        <span className="orbit two" aria-hidden="true" />
        {children}
      </div>
      <h1 className="rise text-shimmer font-display mt-6 pb-1 text-4xl font-bold leading-tight tracking-tight md:text-6xl" style={{ '--i': 1 }}>{greet.headline}</h1>
      <p className="rise mt-3 text-lg text-soft md:text-xl" style={{ '--i': 2 }}>{line}</p>
      <div className="rise w-full" style={{ '--i': 3 }}>
        <NewsFeed onSend={onSend} onOpen={onOpen} disabled={disabled}
          onNews={d => setNewCount((d.new_models || []).length)} />
      </div>
    </div>
  );
}