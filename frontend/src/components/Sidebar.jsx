import React from 'react';

function timeAgo(iso) {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins} min ago`;
  if (mins < 1440) return `${Math.round(mins / 60)} h ago`;
  return `${Math.round(mins / 1440)} d ago`;
}

export default function Sidebar({ chats, activeId, onSelect, onNew, onIncognito, incognito, onDelete, open, onClose, children }) {
  return (
    <>
      {open && <div className="fixed inset-0 z-20 bg-black/40 md:hidden" onClick={onClose} />}
      <aside
        className={`theme-sidebar fixed inset-y-0 left-0 z-30 flex w-72 shrink-0 flex-col border-r border-line bg-panel transition-transform md:static md:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full'}`}
      >
        <div className="flex items-baseline gap-2 px-5 pb-3 pt-5">
          <span className="logo-mark font-display text-3xl font-bold">Chotuu</span>
          <span className="font-nastaliq text-lg leading-none text-accent" lang="ur">چھوٹو</span>
        </div>

        <div className="px-3 pb-2">
          <button
            onClick={onNew}
            className="btn-lift glass w-full rounded-xl px-3 py-2.5 text-left text-sm font-semibold text-accent hover:border-accent"
          >
            + New conversation
          </button>
          <button
            onClick={onIncognito}
            title="Nothing from an incognito chat is saved anywhere: not the chat, not memory, not the logs"
            className={`btn-lift mt-2 w-full rounded-xl border px-3 py-2 text-left text-sm font-semibold ${incognito ? 'border-accent bg-accent/15 text-ink' : 'border-line text-soft hover:border-accent hover:text-ink'}`}
          >
            🕶 {incognito ? 'Incognito chat (active)' : 'Incognito chat'}
          </button>
        </div>

        <nav aria-label="Saved conversations" className="flex-1 space-y-0.5 overflow-y-auto px-2 pb-3">
          {chats.length === 0 && <p className="px-3 py-4 text-sm text-faint">Your conversations will collect here.</p>}
          {chats.map(chat => {
            const active = chat.id === activeId;
            return (
              <div
                key={chat.id}
                onClick={() => onSelect(chat.id)}
                className={`chat-item group relative flex cursor-pointer items-center gap-2 rounded-xl px-3 py-2 text-sm ${active ? 'active bg-surface/80 text-ink' : 'text-soft hover:bg-surface/50 hover:text-ink'}`}
              >
                <div className="min-w-0 flex-1">
                  <div className="truncate">{chat.title}</div>
                  <div className="text-[11px] text-faint">{timeAgo(chat.updated)}</div>
                </div>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    if (window.confirm(`Delete "${chat.title}"?`)) onDelete(chat.id);
                  }}
                  title="Delete conversation"
                  aria-label={`Delete ${chat.title}`}
                  className="rounded px-1 text-faint opacity-0 transition hover:text-danger group-hover:opacity-100 focus:opacity-100"
                >
                  ✕
                </button>
              </div>
            );
          })}
        </nav>
        {children}
      </aside>
    </>
  );
}
