import { useState, useEffect, useRef, useCallback } from 'react';
import { API_BASE, WS_URL } from '../config';

// Immutable update of the last assistant message (React may replay updaters — never mutate)
function patchLastAssistant(prev, patch) {
  const last = prev[prev.length - 1];
  if (!last || last.role !== 'assistant') return prev;
  return [...prev.slice(0, -1), { ...last, ...(typeof patch === 'function' ? patch(last) : patch) }];
}

export function useWebSocket({ onChatCreated } = {}) {
  const [messages, setMessages] = useState([]);
  const [chatId, setChatId] = useState(null);
  const [isConnected, setIsConnected] = useState(false);
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState(null);
  const wsRef = useRef(null);
  const chatIdRef = useRef(null);
  const [incognito, setIncognito] = useState(false);
  const incognitoRef = useRef(false);
  const onChatCreatedRef = useRef(onChatCreated);
  onChatCreatedRef.current = onChatCreated;

  useEffect(() => {
    let ws = null;
    let retryTimer = null;
    let attempt = 0;
    let disposed = false;

    const handle = (data) => {
      switch (data.type) {
        case 'chat':
          chatIdRef.current = data.chat_id;
          setChatId(data.chat_id);
          onChatCreatedRef.current?.(data.chat_id);
          break;
        case 'token':
          setMessages(prev => {
            const last = prev[prev.length - 1];
            if (last && last.role === 'assistant' && last.type !== 'error' && !last.done) {
              return [...prev.slice(0, -1), { ...last, content: last.content + data.content }];
            }
            return [...prev, { role: 'assistant', content: data.content, type: 'text' }];
          });
          break;
        case 'skills':
          // Arrives before the first token: open the reply (or fill in one a status line already opened)
          setMessages(prev => {
            const last = prev[prev.length - 1];
            if (last?.role === 'assistant' && !last.done && !last.content) return patchLastAssistant(prev, { skills: data.skills });
            return [...prev, { role: 'assistant', content: '', type: 'text', skills: data.skills }];
          });
          break;
        case 'images':
          setMessages(prev => patchLastAssistant(prev, { images: data.images, imageQuery: data.query }));
          break;
        case 'sources':
          setMessages(prev => patchLastAssistant(prev, { sources: data.sources }));
          break;
        case 'generated': {
          const { type, ...generated } = data;
          setMessages(prev => patchLastAssistant(prev, { generated }));
          break;
        }
        case 'status':
          setMessages(prev => {
            const last = prev[prev.length - 1];
            if (last?.role === 'user') {
              // e.g. "waiting for the GPU" before anything else: open the reply to show it
              return data.content ? [...prev, { role: 'assistant', content: '', type: 'text', status: data.content }] : prev;
            }
            return patchLastAssistant(prev, { status: data.content });
          });
          break;
        case 'file_result':
          setMessages(prev => patchLastAssistant(prev, { status: null, fileResult: data, content: data.content }));
          break;
        case 'done':
          setIsBusy(false);
          setMessages(prev => {
            const last = prev[prev.length - 1];
            if (!last || last.role !== 'assistant') {
              // Stopped before any token arrived: still close the turn visibly
              return data.stopped ? [...prev, { role: 'assistant', content: '', type: 'text', done: true, stopped: true }] : prev;
            }
            return patchLastAssistant(prev, { done: true, stopped: data.stopped, status: null });
          });
          break;
        case 'butler_step':
          // One line per Butler action; the same id is sent again when the step finishes
          setMessages(prev => patchLastAssistant(prev, last => {
            const steps = last.butler || [];
            const i = steps.findIndex(s => s.id === data.step.id);
            return { butler: i >= 0 ? steps.map((s, j) => (j === i ? { ...s, ...data.step } : s)) : [...steps, data.step] };
          }));
          break;
        case 'videos':
          setMessages(prev => patchLastAssistant(prev, last => ({ videos: [...(last.videos || []), ...data.videos] })));
          break;
        case 'butler_ask':
          setMessages(prev => patchLastAssistant(prev, { butlerAsk: data.ask }));
          break;
        case 'butler_ask_done':
          setMessages(prev => patchLastAssistant(prev, last => (last.butlerAsk?.id === data.id ? { butlerAsk: null } : {})));
          break;
        case 'context':
          setMessages(prev => patchLastAssistant(prev, {
            context: { files: data.files || [], count: data.count || 0, codebase: data.codebase },
          }));
          break;
        case 'error':
          setIsBusy(false);
          setMessages(prev => [...prev, { role: 'assistant', content: data.content, type: 'error', done: true }]);
          break;
        default:
          break;
      }
    };

    const connect = () => {
      if (disposed) return;
      ws = new WebSocket(WS_URL);
      wsRef.current = ws;
      ws.onopen = () => {
        attempt = 0;
        setIsConnected(true);
        setError(null);
      };
      ws.onmessage = (event) => {
        try {
          handle(JSON.parse(event.data));
        } catch (e) {
          console.error('Error parsing message:', e);
        }
      };
      ws.onclose = (event) => {
        setIsConnected(false);
        setIsBusy(false);
        if (disposed) return;
        if (event.code === 4401) { window.location.reload(); return; } // session expired: back to the lock screen
        // Backend restarting: retry with backoff (1s, 2s, 4s ... max 10s)
        const delay = Math.min(10000, 1000 * 2 ** attempt++);
        setError(`Backend unreachable — reconnecting in ${Math.round(delay / 1000)}s...`);
        retryTimer = setTimeout(connect, delay);
      };
    };

    connect();
    return () => {
      // Detach all handlers: StrictMode's discarded socket must not touch state or reconnect
      disposed = true;
      clearTimeout(retryTimer);
      if (ws) {
        ws.onopen = ws.onmessage = ws.onerror = ws.onclose = null;
        ws.close();
      }
    };
  }, []);

  const sendMessage = useCallback((message, attachments = [], codebaseId = null, editSource = null) => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return false;
    const previews = [...attachments.filter(a => a.url).map(a => a.url), ...(editSource ? [editSource.url] : [])];
    setMessages(prev => [...prev, {
      role: 'user', content: message, type: 'text', attachments: attachments.map(a => a.name), previews,
    }]);
    setIsBusy(true);
    ws.send(JSON.stringify({
      message,
      chat_id: chatIdRef.current,
      attachments: attachments.map(a => a.id),
      codebase_id: codebaseId,
      image_engine: localStorage.getItem('chotuu.imageEngine') || 'chroma',
      image_quality: localStorage.getItem('chotuu.imageQuality') || 'standard',
      brain: localStorage.getItem('chotuu.brain') || 'smart',
      incognito: incognitoRef.current,
      edit_source: editSource ? editSource.file : null,
    }));
    return true;
  }, []);

  const stop = useCallback(() => {
    wsRef.current?.readyState === WebSocket.OPEN && wsRef.current.send(JSON.stringify({ type: 'stop' }));
  }, []);

  // Answer a Butler approval card (ok: true | false | 'all') or question card (answer text)
  const replyButler = useCallback((id, ok, answer = '') => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    ws.send(JSON.stringify({ type: 'butler_reply', id, ok, answer }));
    setMessages(prev => patchLastAssistant(prev, last => (last.butlerAsk?.id === id ? { butlerAsk: null } : {})));
  }, []);

  // Incognito: a chat that exists only in the server's memory. Closing it (or the tab) wipes it.
  const wipeIncognito = useCallback(() => {
    const id = chatIdRef.current;
    if (incognitoRef.current && id) {
      fetch(`${API_BASE}/api/chats/${id}`, { method: 'DELETE', keepalive: true }).catch(() => {});
    }
  }, []);

  useEffect(() => {
    window.addEventListener('beforeunload', wipeIncognito);
    return () => window.removeEventListener('beforeunload', wipeIncognito);
  }, [wipeIncognito]);

  const startIncognito = useCallback(() => {
    wipeIncognito();
    incognitoRef.current = true;
    setIncognito(true);
    chatIdRef.current = null;
    setChatId(null);
    setMessages([]);
  }, [wipeIncognito]);

  const openChat = useCallback(async (id) => {
    wipeIncognito();
    incognitoRef.current = false;
    setIncognito(false);
    if (!id) {
      chatIdRef.current = null;
      setChatId(null);
      setMessages([]);
      return;
    }
    const res = await fetch(`${API_BASE}/api/chats/${id}`);
    if (!res.ok) return;
    const chat = await res.json();
    chatIdRef.current = chat.id;
    setChatId(chat.id);
    setMessages(chat.messages);
    return chat;
  }, []);

  return { messages, chatId, sendMessage, stop, openChat, replyButler, isConnected, isBusy, error, incognito, startIncognito };
}
