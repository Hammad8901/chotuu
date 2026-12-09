import React, { useCallback, useEffect, useState } from 'react';
import { API_BASE } from '../config';

async function call(method, path, body) {
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
  return data;
}

export function useCodebases() {
  const [codebases, setCodebases] = useState([]);
  const refresh = useCallback(() => {
    call('GET', '/api/codebases').then(d => setCodebases(d.codebases || [])).catch(() => {});
  }, []);
  useEffect(() => { refresh(); }, [refresh]);
  // Poll while anything is indexing
  useEffect(() => {
    if (!codebases.some(c => c.status === 'indexing' || c.status === 'queued')) return undefined;
    const t = setInterval(refresh, 1500);
    return () => clearInterval(t);
  }, [codebases, refresh]);
  return { codebases, refresh };
}

export default function CodebasePanel({ codebases, refresh, activeId, onSelect }) {
  const [adding, setAdding] = useState(false);
  const [path, setPath] = useState('');
  const [error, setError] = useState('');

  const add = async (e) => {
    e.preventDefault();
    setError('');
    try {
      const cb = await call('POST', '/api/codebases', { path: path.trim().replace(/^"|"$/g, '') });
      setPath('');
      setAdding(false);
      onSelect(cb.id);
      refresh();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <section aria-label="Codebases" className="border-t border-line px-2 py-3">
      <div className="mb-1.5 flex items-center justify-between px-3">
        <h2 className="text-sm font-semibold text-ink">Your code</h2>
        <button onClick={() => setAdding(a => !a)} className="text-xs font-medium text-accent hover:underline">
          {adding ? 'Cancel' : 'Add folder'}
        </button>
      </div>

      {adding && (
        <form onSubmit={add} className="mb-2 space-y-1.5 px-3">
          <input
            autoFocus
            value={path}
            onChange={e => setPath(e.target.value)}
            placeholder="F:\projects\my-app"
            aria-label="Project folder path"
            className="w-full rounded-lg border-line bg-surface px-2.5 py-1.5 font-mono text-xs text-ink focus:border-accent focus:ring-accent"
          />
          <button className="w-full rounded-lg bg-accent py-1.5 text-xs font-medium text-onaccent hover:opacity-90">Index this folder</button>
          {error && <p className="text-[11px] text-danger">{error}</p>}
        </form>
      )}

      {codebases.length === 0 && !adding && (
        <p className="px-3 text-xs leading-snug text-faint">Add a project folder and Chotuu answers from your actual code.</p>
      )}

      <div className="max-h-48 space-y-0.5 overflow-y-auto">
        {codebases.map(cb => {
          const busy = cb.status === 'indexing' || cb.status === 'queued';
          const active = cb.id === activeId;
          return (
            <div
              key={cb.id}
              onClick={() => cb.status === 'ready' && onSelect(active ? null : cb.id)}
              title={cb.root}
              className={`group cursor-pointer rounded-xl px-3 py-1.5 text-sm transition ${active ? 'bg-accent/15 text-ink' : 'text-soft hover:bg-surface/60 hover:text-ink'}`}
            >
              <div className="flex items-center gap-2">
                <span className={`h-2 w-2 shrink-0 rounded-full ${active ? 'bg-accent' : 'border border-faint'}`} />
                <span className="flex-1 truncate">{cb.name}</span>
                <button
                  onClick={e => { e.stopPropagation(); call('POST', `/api/codebases/${cb.id}/reindex`).then(refresh); }}
                  title="Re-index changed files"
                  aria-label={`Re-index ${cb.name}`}
                  className="text-faint opacity-0 hover:text-ink group-hover:opacity-100 focus:opacity-100"
                >↻</button>
                <button
                  onClick={e => {
                    e.stopPropagation();
                    if (window.confirm(`Remove "${cb.name}" from Chotuu's index? Your files are not touched.`)) {
                      call('DELETE', `/api/codebases/${cb.id}`).then(() => { if (active) onSelect(null); refresh(); });
                    }
                  }}
                  title="Remove from index"
                  aria-label={`Remove ${cb.name}`}
                  className="text-faint opacity-0 hover:text-danger group-hover:opacity-100 focus:opacity-100"
                >✕</button>
              </div>
              <div className={`pl-4 text-[11px] ${cb.status === 'error' ? 'text-danger' : 'text-faint'} ${busy ? 'animate-pulse' : ''}`}>
                {cb.status === 'ready' && `${cb.files} files indexed${active ? ' — answering from this' : ''}`}
                {busy && `Indexing… ${cb.progress || ''}`}
                {cb.status === 'error' && (cb.error || 'Indexing failed')}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
