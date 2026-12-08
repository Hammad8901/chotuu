import React, { useCallback, useEffect, useRef, useState } from 'react';
import ChatPanel from './components/ChatPanel';
import Sidebar from './components/Sidebar';
import AppearancePanel from './components/AppearancePanel';
import ThemeScene from './theme/ThemeScene';
import CodebasePanel, { useCodebases } from './components/CodebasePanel';
import { useWebSocket } from './hooks/useWebSocket';
import ModelChip from './components/ModelChip';
import { useTheme } from './theme/useTheme';
import { useFx } from './theme/perf';
import { say, unlockAudio, readAloud, readPrefs, stopReading } from './voice/voice';
import { API_BASE } from './config';
import { lockChotuu } from './components/AuthGate';
import ButlerBanner from './components/ButlerBanner';

function App() {
  const appearance = useTheme();
  const fx = useFx(); // how much animation this device can afford (sets data-fx on the page)
  const [chats, setChats] = useState([]);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [showAppearance, setShowAppearance] = useState(false);
  const [pulse, setPulse] = useState(null); // brief 'happy' / 'error' reaction after a turn

  const refreshChats = useCallback(() => {
    fetch(`${API_BASE}/api/chats`).then(r => r.json()).then(d => setChats(d.chats || [])).catch(() => {});
  }, []);

  const { messages, chatId, sendMessage, stop, openChat, replyButler, isConnected, isBusy, error, incognito, startIncognito } =
    useWebSocket({ onChatCreated: refreshChats });

  const { codebases, refresh: refreshCodebases } = useCodebases();
  const [codebaseId, setCodebaseId] = useState(() => Number(localStorage.getItem('chotuu.codebase')) || null);
  const chooseCodebase = (id) => {
    setCodebaseId(id);
    if (id) localStorage.setItem('chotuu.codebase', String(id));
    else localStorage.removeItem('chotuu.codebase');
  };
  const activeCodebase = codebases.find(c => c.id === codebaseId && c.status === 'ready');

  useEffect(() => { if (isConnected) refreshChats(); }, [isConnected, refreshChats]);

  // ---- light that follows the cursor (window-wide glow + the edge light on glass panels marked data-light)
  useEffect(() => {
    let raf = 0;
    let ev = null;
    const move = (e) => {
      ev = e;
      if (raf) return;
      raf = requestAnimationFrame(() => {
        raf = 0;
        const root = document.documentElement;
        root.style.setProperty('--mx', `${ev.clientX}px`);
        root.style.setProperty('--my', `${ev.clientY}px`);
        const el = ev.target.closest ? ev.target.closest('[data-light]') : null;
        if (el) {
          const r = el.getBoundingClientRect();
          el.style.setProperty('--px', `${ev.clientX - r.left}px`);
          el.style.setProperty('--py', `${ev.clientY - r.top}px`);
        }
      });
    };
    window.addEventListener('pointermove', move, { passive: true });
    return () => { window.removeEventListener('pointermove', move); cancelAnimationFrame(raf); };
  }, []);

  // the background brightens a little with every word that arrives (and when you press send)
  useEffect(() => { window.dispatchEvent(new Event('chotuu-pulse')); }, [messages]);
  // ---- voice + body language around each turn
  const greeted = useRef(false);
  useEffect(() => {
    const first = () => {
      unlockAudio();
      if (!greeted.current) {
        greeted.current = true;
        say('session.start');
      }
    };
    window.addEventListener('pointerdown', first, { once: true });
    window.addEventListener('keydown', first, { once: true });
    return () => { window.removeEventListener('pointerdown', first); window.removeEventListener('keydown', first); };
  }, []);

  const recentSends = useRef([]);
  const turnStarted = useRef(0);
  const send = (text, files, editSource = null) => {
    const now = Date.now();
    recentSends.current = [...recentSends.current.filter(t => now - t < 20000), now];
    stopReading();
    const ok = sendMessage(text, files, activeCodebase ? activeCodebase.id : null, editSource);
    if (ok) {
      turnStarted.current = now;
      if (recentSends.current.length >= 3) say('user.spam');
      else if (Math.random() < 0.5) say('task.acknowledge');
    }
    return ok;
  };

  const wasBusy = useRef(false);
  useEffect(() => {
    if (wasBusy.current && !isBusy) {
      const last = messages[messages.length - 1];
      const failed = last?.type === 'error' || (last?.fileResult && !last.fileResult.success && !last.fileResult.blocked);
      const madeSomething = last?.generated || last?.fileResult?.success;
      const long = Date.now() - turnStarted.current > 12000;
      if (failed) {
        setPulse('error');
        say('task.error');
      } else if (!last?.stopped) {
        setPulse('happy');
        if (readPrefs().auto && last?.content && !madeSomething) readAloud(last.content, `msg-${messages.length - 1}`);
        else if (madeSomething || long) say('task.complete');
      }
      const t = setTimeout(() => setPulse(null), 2400);
      refreshChats();
      wasBusy.current = isBusy;
      return () => clearTimeout(t);
    }
    wasBusy.current = isBusy;
    return undefined;
  }, [isBusy, messages, refreshChats]);

  const selectChat = async (id) => {
    const chat = await openChat(id);
    if (chat && 'codebase_id' in chat) chooseCodebase(chat.codebase_id || null);
    setSidebarOpen(false);
  };

  const deleteChat = async (id) => {
    await fetch(`${API_BASE}/api/chats/${id}`, { method: 'DELETE' });
    if (id === chatId) openChat(null);
    refreshChats();
  };

  return (
    <div className="relative isolate flex h-full overflow-hidden bg-bg text-ink">
      <ThemeScene themeId={appearance.theme.id} dark={appearance.dark} busy={isBusy} tier={fx.tier} />
      <div className="cursor-light pointer-events-none absolute inset-0 -z-10" aria-hidden="true" />
      <Sidebar
        chats={chats}
        activeId={chatId}
        onSelect={selectChat}
        onNew={() => selectChat(null)}
        onIncognito={() => { startIncognito(); setSidebarOpen(false); }}
        incognito={incognito}
        onDelete={deleteChat}
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
      >
        <CodebasePanel codebases={codebases} refresh={refreshCodebases}
          activeId={activeCodebase ? activeCodebase.id : null} onSelect={chooseCodebase} />
      </Sidebar>

      <div className="relative isolate flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between gap-3 px-4 py-3 md:px-6">
          <div className="flex items-center gap-3">
            <button className="rounded-lg px-2 py-1 text-xl text-soft hover:text-ink md:hidden" onClick={() => setSidebarOpen(true)} aria-label="Open conversations">☰</button>
            <span className="text-sm text-soft md:hidden" style={{ fontVariationSettings: "'CASL' 1" }}>Chotuu</span>
          </div>
          <div className="flex items-center gap-3">
            <span className="glass flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs text-soft" aria-live="polite">
              <span className={`h-2 w-2 rounded-full ${isConnected ? 'bg-ok shadow-[0_0_10px_rgb(var(--c-ok))]' : 'animate-pulse bg-danger'}`} />
              {isConnected ? 'Online' : 'Offline'}
            </span>
            <ModelChip />

            <button
              onClick={() => appearance.update({ mode: appearance.dark ? 'light' : 'dark' })}
              aria-label={appearance.dark ? 'Switch to light mode' : 'Switch to dark mode'}
              title={appearance.dark ? 'Light mode' : 'Dark mode'}
              className="btn-lift glass grid h-9 w-9 place-items-center rounded-xl text-soft hover:border-accent hover:text-ink"
            >
              {appearance.dark ? (
                <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4.5" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></svg>
              ) : (
                <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5 8.5 8.5 0 1 0 20.5 14.2z" /></svg>
              )}
            </button>
            <button
              onClick={lockChotuu}
              aria-label="Lock Chotuu"
              title="Lock (asks for the password again)"
              className="btn-lift glass grid h-9 w-9 place-items-center rounded-xl text-soft hover:border-accent hover:text-ink"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></svg>
            </button>
            <button
              onClick={() => setShowAppearance(s => !s)}
              aria-expanded={showAppearance}
              className="btn-lift glass flex h-9 items-center gap-2 rounded-xl px-3 text-sm text-soft hover:border-accent hover:text-ink"
            >
              <span className="h-3.5 w-3.5 rounded-full" style={{ background: 'radial-gradient(circle at 35% 30%, rgb(var(--c-accent2)), rgb(var(--c-accent)))' }} />
              <span className="hidden sm:inline">{appearance.themeId === 'auto' ? `${appearance.theme.name} (auto)` : appearance.theme.name}</span>
            </button>
          </div>
          {showAppearance && <AppearancePanel appearance={appearance} onClose={() => setShowAppearance(false)} />}
        </header>
        <div className="px-4 pb-1 md:hidden"><ModelChip compact /></div>

        {incognito && (
          <div className="mx-4 mb-2 flex items-center justify-between gap-3 rounded-xl border border-accent/40 bg-accent/10 px-4 py-2 text-sm text-ink md:mx-6" role="status">
            <span>🕶 <b>Incognito.</b> Nothing here is saved: no chat history, no memory, no logs, no files. Closing this chat wipes it.</span>
            <button onClick={() => selectChat(null)} className="btn-lift shrink-0 rounded-lg border border-line px-3 py-1 text-xs font-semibold hover:border-accent">End &amp; wipe</button>
          </div>
        )}

        {error && (
          <div className="mx-4 mb-2 rounded-xl border border-danger/40 bg-danger/10 px-4 py-2 text-sm text-danger md:mx-6" role="status">
            {error}
          </div>
        )}

        <ButlerBanner shownIds={messages.filter(m => m.butlerAsk).map(m => m.butlerAsk.id)} onOpenChat={(id) => selectChat(id)} />

        <ChatPanel
          key={chatId || 'new'}
          messages={messages}
          onSendMessage={send}
          onStop={stop}
          onButlerReply={replyButler}
          isConnected={isConnected}
          isBusy={isBusy}
          codebaseName={activeCodebase ? activeCodebase.name : null}
          pulse={pulse}
        />
      </div>
    </div>
  );
}

export default App;
