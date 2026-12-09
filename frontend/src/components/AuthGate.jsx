import React, { useEffect, useRef, useState } from 'react';
import Chotuu from './Chotuu';
import { API_BASE } from '../config';
import { useTheme } from '../theme/useTheme';

// Nothing of the app (chats, memory, socket) loads until the backend confirms a valid login session
export default function AuthGate({ children }) {
  const [state, setState] = useState('checking'); // checking | locked | open | offline
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const inputRef = useRef(null);

  const check = () => fetch(`${API_BASE}/api/auth/status`, { credentials: 'same-origin' })
    .then(r => r.json())
    .then(d => setState(d.authed ? 'open' : 'locked'))
    .catch(() => setState('offline'));

  useEffect(() => { check(); }, []);
  useEffect(() => {
    if (state === 'offline') {
      const t = setTimeout(check, 3000);
      return () => clearTimeout(t);
    }
    if (state === 'locked') inputRef.current?.focus();
    return undefined;
  }, [state]);

  const login = async (e) => {
    e.preventDefault();
    if (!password || busy) return;
    setBusy(true);
    setError('');
    try {
      const res = await fetch(`${API_BASE}/api/auth/login`, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password }),
      });
      if (res.ok) {
        setPassword('');
        setState('open');
      } else {
        const d = await res.json().catch(() => ({}));
        setError(d.detail || 'Wrong password');
        setPassword('');
        inputRef.current?.focus();
      }
    } catch {
      setError('Can’t reach Chotuu — is the backend running?');
    } finally {
      setBusy(false);
    }
  };

  if (state === 'open') return children;

  return (
    <LockScreen state={state} password={password} setPassword={setPassword} error={error} busy={busy}
      inputRef={inputRef} login={login} />
  );
}

// Separate component so the theme colours apply while locked (App, which normally sets them, isn't mounted yet)
function LockScreen({ state, password, setPassword, error, busy, inputRef, login }) {
  useTheme();
  return (
    <div className="grid h-full place-items-center bg-bg px-6 text-ink">
      <form onSubmit={login} className="flex w-full max-w-xs flex-col items-center">
        <Chotuu mood={state === 'checking' || state === 'offline' ? 'sleep' : error ? 'error' : 'idle'} size={120} />
        <h1 className="font-display mt-4 text-2xl font-bold">Chotuu is locked</h1>
        {state === 'offline' ? (
          <p className="mt-3 text-sm text-soft">Waiting for Chotuu to wake up…</p>
        ) : state === 'checking' ? (
          <p className="mt-3 text-sm text-soft">Checking…</p>
        ) : (
          <>
            <label htmlFor="chotuu-password" className="sr-only">Password</label>
            <input
              id="chotuu-password"
              ref={inputRef}
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Password"
              className="mt-5 w-full rounded-xl border-line bg-surface px-4 py-2.5 text-ink placeholder:text-faint focus:border-accent focus:ring-accent"
            />
            <button type="submit" disabled={!password || busy}
              className="mt-3 w-full rounded-xl bg-accent py-2.5 text-sm font-semibold text-onaccent transition hover:opacity-90 disabled:opacity-40">
              {busy ? 'Checking…' : 'Unlock'}
            </button>
            <p className="mt-3 h-5 text-sm text-danger" role="alert">{error}</p>
          </>
        )}
      </form>
    </div>
  );
}

export async function lockChotuu() {
  await fetch(`${API_BASE}/api/auth/logout`, { method: 'POST', credentials: 'same-origin' }).catch(() => {});
  window.location.reload();
}
