// JARVIS voice lines (openpeon-jarvis pack by FlynnCruse, CC BY-NC 4.0 — personal, non-commercial use).
// Plays a random line per event and publishes a live loudness level so Chotuu's mouth can move with it.

const BASE = '/voice/jarvis/';
const PREF_KEY = 'chotuu.voice';

let manifest = null;
let ctx = null;
let analyser = null;
let current = null;
let currentRead = null; // AudioBufferSourceNode of the reply being read aloud
let unlocked = false;
const lastPlayed = {};
const listeners = new Set();

export function voicePrefs() {
  try {
    return { enabled: true, volume: 0.8, ...JSON.parse(localStorage.getItem(PREF_KEY) || '{}') };
  } catch {
    return { enabled: true, volume: 0.8 };
  }
}

export function setVoicePrefs(patch) {
  const next = { ...voicePrefs(), ...patch };
  localStorage.setItem(PREF_KEY, JSON.stringify(next));
  if (current) current.volume = next.volume;
  return next;
}

async function loadManifest() {
  if (!manifest) manifest = await fetch(`${BASE}openpeon.json`).then(r => r.json());
  return manifest;
}

// Browsers only allow audio after the first click/key press on the page
export function unlockAudio() {
  if (unlocked) return;
  unlocked = true;
  ctx = new (window.AudioContext || window.webkitAudioContext)();
  analyser = ctx.createAnalyser();
  analyser.fftSize = 256;
  analyser.connect(ctx.destination);
}

export function onLevel(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

function pump() {
  if (!analyser || (!current && !currentRead)) {
    listeners.forEach(fn => fn(0));
    return;
  }
  const data = new Uint8Array(analyser.fftSize);
  analyser.getByteTimeDomainData(data);
  let sum = 0;
  for (const v of data) sum += ((v - 128) / 128) ** 2;
  const level = Math.min(1, Math.sqrt(sum / data.length) * 4);
  listeners.forEach(fn => fn(level));
  requestAnimationFrame(pump);
}

// category: session.start | task.acknowledge | task.complete | task.error | input.required | resource.limit | user.spam
export async function say(category) {
  const prefs = voicePrefs();
  if (!prefs.enabled || !unlocked || currentRead) return null; // never talk over a reply being read
  const pack = await loadManifest();
  const lines = pack.categories[category]?.sounds || [];
  if (!lines.length) return null;
  let pick;
  do {
    pick = lines[Math.floor(Math.random() * lines.length)];
  } while (lines.length > 1 && pick.file === lastPlayed[category]);
  lastPlayed[category] = pick.file;

  if (current) current.pause();
  const audio = new Audio(BASE + pick.file);
  audio.volume = prefs.volume;
  current = audio;
  if (ctx) {
    if (ctx.state === 'suspended') await ctx.resume();
    ctx.createMediaElementSource(audio).connect(analyser);
  }
  audio.addEventListener('ended', () => {
    if (current === audio) current = null;
  });
  try {
    await audio.play();
    requestAnimationFrame(pump);
  } catch {
    current = null;
  }
  return pick.label;
}

// ------------------------------------------------------------------ read replies aloud (/api/tts)
// "jarvis" = Piper jarvis-high (jgkawell/jarvis, fan-made, personal use only), the rest are Kokoro voices

const READ_KEY = 'chotuu.readAloud';
export const READ_VOICES = [
  { id: 'jarvis', name: 'J.A.R.V.I.S.' },
  { id: 'bm_george', name: 'George (Kokoro)' },
  { id: 'bm_lewis', name: 'Lewis (Kokoro)' },
  { id: 'bm_daniel', name: 'Daniel (Kokoro)' },
];
const readListeners = new Set();
let readToken = 0;
let suitChain = null;

export function readPrefs() {
  try {
    const p = { auto: false, voice: 'jarvis', speed: 1.0, effect: true, ...JSON.parse(localStorage.getItem(READ_KEY) || '{}') };
    if (!READ_VOICES.some(v => v.id === p.voice)) p.voice = 'jarvis';
    return p;
  } catch {
    return { auto: false, voice: 'jarvis', speed: 1.0, effect: true };
  }
}

export function setReadPrefs(patch) {
  const next = { ...readPrefs(), ...patch };
  localStorage.setItem(READ_KEY, JSON.stringify(next));
  return next;
}

export function onReading(fn) {
  readListeners.add(fn);
  return () => readListeners.delete(fn);
}
const setReading = (id) => readListeners.forEach(fn => fn(id));

// "In-the-suit AI" colouring: trim rumble, lift presence, add a short metallic room
function suitInput() {
  if (suitChain) return suitChain;
  const hp = ctx.createBiquadFilter(); hp.type = 'highpass'; hp.frequency.value = 140;
  const presence = ctx.createBiquadFilter(); presence.type = 'peaking'; presence.frequency.value = 3200; presence.gain.value = 3.5;
  const verb = ctx.createConvolver();
  const len = Math.floor(ctx.sampleRate * 0.32);
  const ir = ctx.createBuffer(2, len, ctx.sampleRate);
  for (let ch = 0; ch < 2; ch++) {
    const d = ir.getChannelData(ch);
    for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, 3.2) * (i % 97 < 3 ? 1.6 : 1);
  }
  verb.buffer = ir;
  const wet = ctx.createGain(); wet.gain.value = 0.16;
  hp.connect(presence);
  presence.connect(analyser);
  presence.connect(verb); verb.connect(wet); wet.connect(analyser);
  suitChain = hp;
  return suitChain;
}

function chunksOf(text) {
  const clean = text.replace(/```[\s\S]*?```/g, '. ').replace(/\n+/g, ' ');
  const sentences = clean.match(/[^.!?]+[.!?]+["')\]]*|[^.!?]+$/g) || [];
  const chunks = [];
  let buf = '';
  for (const s of sentences) {
    if ((buf + s).length > 220 && buf) { chunks.push(buf.trim()); buf = ''; }
    buf += s;
  }
  if (buf.trim()) chunks.push(buf.trim());
  return chunks.filter(c => /[a-z0-9]/i.test(c));
}

async function fetchChunk(text, prefs) {
  try {
    const res = await fetch('/api/tts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, voice: prefs.voice, speed: prefs.speed }),
    });
    if (!res.ok) return null;
    return await ctx.decodeAudioData(await res.arrayBuffer());
  } catch {
    return null;
  }
}

function playBuffer(buffer, prefs, token) {
  return new Promise((resolve) => {
    if (token !== readToken) return resolve();
    const src = ctx.createBufferSource();
    src.buffer = buffer;
    const gain = ctx.createGain();
    gain.gain.value = voicePrefs().volume;
    src.connect(gain);
    gain.connect(prefs.effect ? suitInput() : analyser);
    src.onended = () => { if (currentRead === src) currentRead = null; resolve(); };
    currentRead = src;
    src.start();
    requestAnimationFrame(pump);
  });
}

export function stopReading() {
  readToken++;
  if (currentRead) { try { currentRead.stop(); } catch { /* already stopped */ } }
  currentRead = null;
  setReading(null);
}

// Read a reply aloud, sentence by sentence; the next chunk is synthesised while the current one plays
export async function readAloud(text, id = 'reply') {
  unlockAudio();
  stopReading();
  if (current) current.pause();
  const token = ++readToken;
  const prefs = readPrefs();
  const chunks = chunksOf(text);
  if (!chunks.length) return;
  if (ctx.state === 'suspended') await ctx.resume();
  setReading(id);
  let next = fetchChunk(chunks[0], prefs);
  for (let i = 0; i < chunks.length; i++) {
    const buffer = await next;
    if (token !== readToken) return;
    next = i + 1 < chunks.length ? fetchChunk(chunks[i + 1], prefs) : null;
    if (buffer) await playBuffer(buffer, prefs, token);
  }
  if (token === readToken) setReading(null);
}
