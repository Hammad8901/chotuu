import React, { useEffect, useState } from 'react';

// Always-visible "who is working for me": the chat model and the picture engine currently selected.
const ENGINE_SHORT = { chroma: 'Chroma1-HD', flux: 'FLUX schnell', flux_dev: 'FLUX dev', sdxl: 'SDXL' };

export default function ModelChip({ compact = false }) {
  const [chat, setChat] = useState(null);
  const [names, setNames] = useState({});
  const [, tick] = useState(0);

  useEffect(() => {
    let alive = true;
    const load = () => {
      fetch('/api/active-models').then(r => r.json()).then(d => alive && setChat(d.chat)).catch(() => {});
      fetch('/api/models').then(r => r.json())
        .then(d => alive && setNames(Object.fromEntries((d.models || []).map(m => [m.id, m.name])))).catch(() => {});
      tick(n => n + 1); // re-read the picks stored in the browser (they change from the Settings panel)
    };
    load();
    const t = setInterval(load, 5000);
    return () => { alive = false; clearInterval(t); };
  }, []);

  if (!chat) return null;
  const brain = localStorage.getItem('chotuu.brain') || 'smart';
  const engine = localStorage.getItem('chotuu.imageEngine') || 'chroma';
  const chatName = (chat[brain] || chat.smart || '').replace(/\s*\(.*\)\s*$/, '').trim() || brain;
  const picName = ENGINE_SHORT[engine] || names[engine] || engine;
  return (
    <span className={compact ? 'flex flex-wrap items-center gap-x-2 text-[11px] text-soft'
      : 'glass hidden items-center gap-2 rounded-full px-3 py-1.5 text-xs text-soft md:flex'}
      title={`Chat model: ${chat[brain] || brain}\nPicture engine: ${picName} (change it in Settings → Models)`}>
      <span>🧠 {chatName}</span>
      <span className="text-faint">·</span>
      <span>🎨 {picName}</span>
    </span>
  );
}
