import React, { useEffect, useRef, useState } from 'react';
import { API_BASE } from '../config';
import { ButlerAsk } from './ChatPanel';

// The bar at the top while the Butler / Autopilot / daily clips job is working. Click it to open the full picture:
// what it's doing right now, which stage it's in, counts, how long it's been going, a time estimate, and the log.
// Also shows (on every device, phone included) anything waiting for your answer.

const ICON = { running: '⏳', done: '✓', error: '✗', denied: '⊘' };
const ICON_COLOR = { running: 'text-accent', done: 'text-ok', error: 'text-danger', denied: 'text-faint' };

const fmtMin = (m) => (m < 1 ? 'under a minute' : m < 60 ? `${Math.round(m)} min` : `${Math.floor(m / 60)} h ${Math.round(m % 60)} min`);
const clock = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });

export default function ButlerBanner({ shownIds = [], onOpenChat }) {
  const [status, setStatus] = useState(null);
  const [pending, setPending] = useState([]);
  const [open, setOpen] = useState(false);
  const [now, setNow] = useState(() => Date.now() / 1000);
  const etaRef = useRef({ v: null, at: 0 }); // when the current time estimate was made, so it can count down between updates

  useEffect(() => {
    let alive = true;
    const poll = () => Promise.all([
      fetch(`${API_BASE}/api/butler/status`).then(r => r.json()),
      fetch(`${API_BASE}/api/butler/pending`).then(r => r.json()),
    ]).then(([s, p]) => { if (alive) { setStatus(s); setPending(p.pending || []); } }).catch(() => {});
    poll();
    const t = setInterval(poll, open ? 2000 : 5000); // quicker while the panel is open
    return () => { alive = false; clearInterval(t); };
  }, [open]);

  useEffect(() => {
    if (!status?.running) return undefined;
    const t = setInterval(() => setNow(Date.now() / 1000), 1000); // the clock keeps ticking between updates
    return () => clearInterval(t);
  }, [status?.running]);

  const reply = (id, ok, answer = '') => {
    setPending(p => p.filter(a => a.id !== id));
    fetch(`${API_BASE}/api/butler/reply`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id, ok, answer }),
    }).catch(() => {});
  };
  const stopTask = () => fetch(`${API_BASE}/api/butler/stop`, { method: 'POST' }).catch(() => {});

  const info = status?.info || {};
  const log = status?.log || [];
  const elapsedMin = status?.started ? Math.max(0, (now - status.started) / 60) : 0;
  const eta = info.eta_min; // minutes left, as estimated at the moment of the last update
  if (eta !== etaRef.current.v) etaRef.current = { v: eta, at: status?.eta_at || Date.now() / 1000 };
  const sinceEta = (now - etaRef.current.at) / 60;
  const etaLeft = eta == null ? null : Math.max(0, eta - sinceEta); // counts down every second
  const overrun = eta != null && sinceEta > eta + 1; // taking longer than estimated
  const last = log[log.length - 1] || (status?.recent || []).slice(-1)[0];
  const stages = info.stages || [];
  const isDaily = status?.kind === 'daily';
  // a progress bar from time spent versus time expected (only when there's an estimate)
  const pct = etaLeft != null ? Math.min(97, Math.round((elapsedMin / Math.max(0.5, elapsedMin + etaLeft)) * 100)) : null;
  const waiting = pending.filter(a => !shownIds.includes(a.id));
  if (!status?.running && !waiting.length) return null;

  return (
    <div className="mx-4 mb-2 space-y-2 md:mx-6">
      {status?.running && (
        <div className="glass overflow-hidden rounded-2xl" role="region" aria-label="Task progress">
          <button type="button" onClick={() => setOpen(o => !o)} aria-expanded={open}
            className="flex w-full items-center gap-3 px-3.5 py-2.5 text-left text-xs text-soft transition hover:bg-accent/5">
            <span className="relative flex h-2.5 w-2.5 shrink-0">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-accent opacity-60" />
              <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-accent" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate">
                <b className="text-ink">{isDaily ? 'Daily clips' : status.auto ? 'Autopilot' : 'Butler'}</b>
                {last ? <> · {last.title}</> : null}
              </span>
              <span className="block text-[11px] text-faint">
                {fmtMin(elapsedMin)} so far
                {eta != null
                  ? (overrun ? ' · taking longer than estimated, still going'
                    : etaLeft < 1 ? ' · almost done with this step'
                      : ` · about ${fmtMin(Math.ceil(etaLeft))} left`)
                  : isDaily ? '' : ' · time depends on the task'}
              </span>
            </span>
            <span className={`shrink-0 text-faint transition-transform duration-300 ${open ? 'rotate-180' : ''}`} aria-hidden="true">▾</span>
          </button>
          <div className="h-[3px] w-full bg-line/40">
            <div className={`h-full bg-gradient-to-r from-accent to-accent2 transition-all duration-1000 ${pct == null ? 'w-1/3 animate-pulse' : ''}`}
              style={pct == null ? undefined : { width: `${Math.max(4, pct)}%` }} />
          </div>

          {open && (
            <div className="space-y-3 px-3.5 pb-3.5 pt-3">
              {/* what it is doing right now */}
              <div>
                <p className="text-[11px] uppercase tracking-wider text-faint">Right now</p>
                <p className="mt-0.5 text-sm text-ink">{last ? last.title : 'Starting…'}</p>
              </div>

              {/* stage tracker (daily clips) */}
              {stages.length > 0 && (
                <ol className="flex flex-wrap gap-1.5" aria-label="Stages">
                  {stages.map((name, i) => {
                    const cur = i === info.stage;
                    const done = i < (info.stage ?? 0);
                    return (
                      <li key={name} className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] transition ${cur ? 'border-accent bg-accent/15 text-ink' : done ? 'border-ok/40 text-ok' : 'border-line text-faint'}`}>
                        <span aria-hidden="true" className={cur ? 'animate-pulse' : ''}>{done ? '✓' : cur ? '●' : '○'}</span>{name}
                      </li>
                    );
                  })}
                </ol>
              )}

              {/* counters */}
              {isDaily && info.videos_total > 0 && (
                <dl className="grid grid-cols-3 gap-2 text-center">
                  {[['Videos done', `${info.videos_done || 0} / ${info.videos_total}`],
                    ['Shorts made', info.clips_made || 0],
                    ['Uploaded', info.uploading === false ? 'off' : info.uploads_done || 0]].map(([k, v]) => (
                    <div key={k} className="rounded-xl border border-line/60 bg-bg/40 px-2 py-1.5">
                      <dd className="text-base font-semibold text-ink">{v}</dd>
                      <dt className="text-[10px] uppercase tracking-wider text-faint">{k}</dt>
                    </div>
                  ))}
                </dl>
              )}

              <p className="text-[11px] leading-snug text-faint">
                {eta != null
                  ? 'The time left is an estimate based on how long earlier steps took. It gets more accurate as the run goes on.'
                  : isDaily ? 'The time estimate appears once it knows how many videos it will make.' : 'No time estimate for this kind of task: it depends on what it finds.'}
              </p>

              {/* activity log */}
              <div>
                <p className="mb-1 text-[11px] uppercase tracking-wider text-faint">Activity ({log.length})</p>
                <ol className="max-h-56 space-y-1 overflow-y-auto pr-1 text-xs" aria-label="Activity log">
                  {[...log].reverse().map((l, idx) => {
                    const live = idx === 0;
                    const state = live ? 'running' : l.state;
                    return (
                      <li key={l.id} className="flex gap-2">
                        <span className="w-[4.2rem] shrink-0 font-mono text-[10px] leading-5 text-faint">{clock(l.t)}</span>
                        <span className={`w-3 shrink-0 leading-5 ${ICON_COLOR[state] || 'text-soft'} ${live ? 'animate-pulse' : ''}`}>{ICON[state] || '•'}</span>
                        <span className="min-w-0 break-words text-soft">{l.title}{l.result ? <span className="text-faint"> — {String(l.result).split('\n')[0].slice(0, 90)}</span> : null}</span>
                      </li>
                    );
                  })}
                  {log.length === 0 && <li className="text-faint">Nothing yet: it's getting started.</li>}
                </ol>
              </div>

              <div className="flex flex-wrap gap-2">
                {status.chat_id && onOpenChat && (
                  <button type="button" onClick={() => onOpenChat(status.chat_id)}
                    className="btn-lift rounded-lg border border-line px-3 py-1.5 text-xs text-soft hover:border-accent hover:text-ink">Open its chat</button>
                )}
                <button type="button" onClick={stopTask}
                  className="btn-lift rounded-lg border border-danger/50 px-3 py-1.5 text-xs text-danger hover:bg-danger/10">Stop</button>
              </div>
            </div>
          )}
        </div>
      )}
      {waiting.map(a => <ButlerAsk key={a.id} ask={a} onReply={reply} />)}
    </div>
  );
}
