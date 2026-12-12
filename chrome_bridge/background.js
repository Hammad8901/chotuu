// Chotuu Bridge: connects YOUR Chrome to Chotuu on this PC (ws://127.0.0.1:3000/ws/bridge).
// Safety:
//  - Works ONLY in tabs it opened itself (grouped as "Chotuu"), plus tabs those tabs open. Your own tabs are never touched.
//  - Both sides prove they know the pairing secret (pairing.json, written here by Chotuu) before any command runs,
//    so no other program can drive your browser through this extension.
//  - The rules about what Chotuu may do (payments, logins, passwords, submit buttons) are enforced by Chotuu itself.

const URL_WS = 'ws://127.0.0.1:3000/ws/bridge';
let ws = null;
let trusted = false;
let secret = null;
const workTabs = new Set(); // tabs Chotuu may act in
let currentTab = null;
const attached = new Set();
let lastStatus = 'starting';

// ---------------------------------------------------------------- pairing + crypto
async function loadSecret() {
  if (secret) return secret;
  const r = await fetch(chrome.runtime.getURL('pairing.json'), { cache: 'no-store' });
  secret = (await r.json()).secret;
  return secret;
}

async function hmac(message) {
  const key = await crypto.subtle.importKey('raw', new TextEncoder().encode(await loadSecret()),
    { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const sig = await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(message));
  return [...new Uint8Array(sig)].map(b => b.toString(16).padStart(2, '0')).join('');
}

const randomHex = () => [...crypto.getRandomValues(new Uint8Array(16))].map(b => b.toString(16).padStart(2, '0')).join('');

// ---------------------------------------------------------------- connection
function setStatus(s) {
  lastStatus = s;
  chrome.action.setBadgeText({ text: s === 'connected' ? 'ON' : '' });
  chrome.action.setBadgeBackgroundColor({ color: '#2E7D4F' });
}

function connect() {
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
  trusted = false;
  let myNonce = null;
  try {
    ws = new WebSocket(URL_WS);
  } catch (e) {
    setStatus('Chotuu not running');
    return;
  }
  ws.onmessage = async (event) => {
    let msg;
    try { msg = JSON.parse(event.data); } catch { return; }
    if (msg.type === 'challenge') {
      myNonce = randomHex();
      ws.send(JSON.stringify({ type: 'hello', proof: await hmac('client:' + msg.nonce), nonce: myNonce }));
    } else if (msg.type === 'welcome') {
      if (msg.proof !== await hmac('server:' + myNonce)) { ws.close(); setStatus('pairing mismatch'); return; }
      trusted = true;
      setStatus('connected');
    } else if (msg.type === 'cmd' && trusted) {
      let reply;
      try {
        reply = { id: msg.id, ok: true, result: await run(msg.cmd, msg.args || {}) };
      } catch (e) {
        reply = { id: msg.id, ok: false, error: String(e && e.message || e) };
      }
      if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'result', ...reply }));
    }
  };
  ws.onclose = () => { trusted = false; setStatus('Chotuu not running'); ws = null; setTimeout(connect, 5000); };
  ws.onerror = () => {};
}

// keep the service worker alive while connected, and reconnect when Chotuu starts later
setInterval(() => { if (ws && ws.readyState === WebSocket.OPEN) ws.send('{"type":"ping"}'); else connect(); }, 20000);
chrome.alarms.create('chotuu-keepalive', { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(() => connect());
chrome.runtime.onStartup.addListener(() => connect());
chrome.runtime.onInstalled.addListener(() => connect());
chrome.runtime.onMessage.addListener((m, _s, respond) => {
  if (m === 'status') respond({ status: lastStatus, tabs: [...workTabs] });
  if (m === 'reconnect') { connect(); respond({ ok: true }); }
});
connect();

// ---------------------------------------------------------------- Chotuu's tabs
chrome.tabs.onCreated.addListener((tab) => {
  if (tab.openerTabId && workTabs.has(tab.openerTabId)) { // "apply on company site" opens new tabs: follow them
    workTabs.add(tab.id);
    currentTab = tab.id;
  }
});
chrome.tabs.onRemoved.addListener((id) => {
  workTabs.delete(id);
  attached.delete(id);
  if (currentTab === id) currentTab = [...workTabs].pop() || null;
});
chrome.debugger.onDetach.addListener((src) => attached.delete(src.tabId));

async function ensureTab() {
  if (currentTab && workTabs.has(currentTab)) {
    try { await chrome.tabs.get(currentTab); return currentTab; } catch { workTabs.delete(currentTab); }
  }
  const tab = await chrome.tabs.create({ url: 'about:blank', active: true });
  workTabs.add(tab.id);
  currentTab = tab.id;
  try {
    const group = await chrome.tabs.group({ tabIds: [tab.id] });
    await chrome.tabGroups.update(group, { title: 'Chotuu', color: 'cyan' });
  } catch { /* tab groups unavailable: fine */ }
  return tab.id;
}

async function attach(tabId) {
  if (attached.has(tabId)) return;
  await chrome.debugger.attach({ tabId }, '1.3');
  attached.add(tabId);
}

function waitLoaded(tabId, timeout = 15000) {
  return new Promise((resolve) => {
    const done = () => { chrome.tabs.onUpdated.removeListener(listener); clearTimeout(t); resolve(); };
    const listener = (id, info) => { if (id === tabId && info.status === 'complete') done(); };
    const t = setTimeout(done, timeout);
    chrome.tabs.onUpdated.addListener(listener);
    chrome.tabs.get(tabId).then(tab => { if (tab.status === 'complete') done(); }).catch(done);
  });
}

async function cdp(tabId, method, params = {}) {
  await attach(tabId);
  return chrome.debugger.sendCommand({ tabId }, method, params);
}

// ---------------------------------------------------------------- commands (all inside Chotuu's own tabs)
async function run(cmd, args) {
  const tabId = await ensureTab();
  switch (cmd) {
    case 'navigate':
      if (!/^https?:\/\//.test(args.url)) throw new Error('only http(s) addresses');
      await chrome.tabs.update(tabId, { url: args.url });
      await new Promise(r => setTimeout(r, 300));
      await waitLoaded(tabId, args.timeout || 45000);
      return true;
    case 'wait':
      await waitLoaded(tabId, args.timeout || 8000);
      await new Promise(r => setTimeout(r, args.settle || 900));
      return true;
    case 'eval': {
      const r = await cdp(tabId, 'Runtime.evaluate', { expression: args.expr, returnByValue: true, awaitPromise: true });
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
      return r.result?.value;
    }
    case 'cdp': {
      const allowed = /^(Input\.|DOM\.(getDocument|querySelector|setFileInputFiles|describeNode)$|Page\.(navigate|reload)$)/;
      if (!allowed.test(args.method)) throw new Error(`not allowed: ${args.method}`);
      return cdp(tabId, args.method, args.params || {});
    }
    case 'info': {
      const tab = await chrome.tabs.get(tabId);
      return { url: tab.url, title: tab.title, tabId };
    }
    case 'tabs': {
      const tabs = await Promise.all([...workTabs].map(id => chrome.tabs.get(id).catch(() => null)));
      return tabs.filter(Boolean).map((t, i) => ({ index: i, title: t.title, url: t.url, current: t.id === currentTab }));
    }
    case 'switch': {
      const ids = [...workTabs];
      const id = ids[args.index];
      if (!id) throw new Error('no such Chotuu tab');
      currentTab = id;
      await chrome.tabs.update(id, { active: true });
      return true;
    }
    case 'back':
      await chrome.tabs.goBack(tabId);
      await waitLoaded(tabId, 15000);
      return true;
    default:
      throw new Error(`unknown command ${cmd}`);
  }
}
