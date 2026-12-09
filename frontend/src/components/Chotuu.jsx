import React, { useEffect, useId, useRef, useState } from 'react';
import { onLevel, say, unlockAudio } from '../voice/voice';
import { ACTS, C, FALL, GRUMPY, PET, chooseAct, hand, randomParams } from './chotuu/acts';

// Moods (from the conversation): idle · listening · thinking · speaking · happy · error · sleep.
// While idle, Chotuu entertains himself with random acts; poke him and he falls on his bum.
const LABELS = {
  idle: 'Chotuu — poke him!', listening: 'Chotuu is listening', thinking: 'Chotuu is thinking',
  speaking: 'Chotuu is answering', happy: 'Chotuu is pleased', error: 'Chotuu hit a problem', sleep: 'Chotuu is offline',
};
const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const currentTheme = () => document.documentElement.dataset.theme || 'lapis';
const EYE_DIRS = { left: { x: -3.6, y: 0 }, right: { x: 3.6, y: 0 }, up: { x: 0.5, y: -2.9 }, down: { x: 0, y: 2.9 } };

// ------------------------------------------------------------------ face parts

function Eyes({ kind, gaze, now }) {
  const at = [{ x: 39, y: 54.5 }, { x: 61, y: 54.5 }];
  const glow = C.a2;
  switch (kind) {
    case 'closed':
      return <g stroke={glow} strokeWidth="3" fill="none" strokeLinecap="round">{at.map((e, i) => <path key={i} d={`M${e.x - 5} ${e.y} q5 4 10 0`} />)}</g>;
    case 'happy':
      return <g stroke={glow} strokeWidth="3.2" fill="none" strokeLinecap="round">{at.map((e, i) => <path key={i} d={`M${e.x - 5} ${e.y + 2} q5 -7 10 0`} />)}</g>;
    case 'wink':
      return (
        <g>
          <rect x={34.5 + gaze.x} y={48.5 + gaze.y} width="9" height="12" rx="4.5" fill={glow} />
          <path d="M56 56 q5 -6 10 0" stroke={glow} strokeWidth="3.2" fill="none" strokeLinecap="round" />
        </g>
      );
    case 'wide':
      return <g>{at.map((e, i) => <g key={i}><circle cx={e.x} cy={e.y} r="6.4" fill={glow} /><circle cx={e.x + gaze.x * 0.5} cy={e.y + gaze.y * 0.5} r="2.6" fill={C.code} /></g>)}</g>;
    case 'flat':
      return <g fill={glow}>{at.map((e, i) => <rect key={i} x={e.x - 6} y={e.y - 1.6} width="12" height="3.2" rx="1.6" />)}</g>;
    case 'squint':
      return <g stroke={glow} strokeWidth="2.8" fill="none" strokeLinecap="round"><path d="M34 51 l8 3.5 l-8 3.5" /><path d="M66 51 l-8 3.5 l8 3.5" /></g>;
    case 'heart':
      return <g fill="#FF6B8B">{at.map((e, i) => <path key={i} d={`M${e.x} ${e.y + 5} l-5.5 -5.5 a3 3 0 0 1 5.5 -4 a3 3 0 0 1 5.5 4 z`} />)}</g>;
    case 'star':
      return <g>{at.map((e, i) => {
        const pts = Array.from({ length: 10 }, (_, k) => {
          const a = (Math.PI / 5) * k;
          const r = k % 2 ? 2.6 : 6;
          return `${e.x + r * Math.sin(a)},${e.y - r * Math.cos(a)}`;
        }).join(' ');
        return <polygon key={i} points={pts} fill="#FFD166" />;
      })}</g>;
    case 'spiral': {
      const spin = (now / 4) % 360;
      return <g stroke={glow} strokeWidth="1.6" fill="none">{at.map((e, i) => (
        <path key={i} transform={`rotate(${i ? -spin : spin} ${e.x} ${e.y})`}
          d={`M${e.x} ${e.y} m0 -1 a1 1 0 1 1 -1 1 a2.5 2.5 0 1 1 2.5 2.5 a4 4 0 1 1 -4 -4 a5.5 5.5 0 1 1 5.5 5.5`} />
      ))}</g>;
    }
    default:
      return (
        <g>
          <rect x={34.5 + gaze.x} y={48.5 + gaze.y} width="9" height="12" rx="4.5" fill={glow} />
          <rect x={56.5 + gaze.x} y={48.5 + gaze.y} width="9" height="12" rx="4.5" fill={glow} />
          <circle cx={38 + gaze.x} cy={51.5 + gaze.y} r="1.7" fill="white" opacity="0.85" />
          <circle cx={60 + gaze.x} cy={51.5 + gaze.y} r="1.7" fill="white" opacity="0.85" />
        </g>
      );
  }
}

function Mouth({ kind, level, now }) {
  const glow = C.a2;
  switch (kind) {
    case 'smile': return <path d="M45 65 q5 4.5 10 0" stroke={glow} strokeWidth="2.6" fill="none" strokeLinecap="round" />;
    case 'grin': return <path d="M43 64 q7 8 14 0 z" fill={glow} />;
    case 'o': return <ellipse cx="50" cy="67" rx="2.6" ry="3" fill={glow} />;
    case 'big': return <ellipse cx="50" cy="68" rx="4.5" ry="5.5" fill={glow} />;
    case 'chew': return <rect x="46" y={66 - Math.abs(Math.sin(now / 90)) * 2} width="8" height={1.6 + Math.abs(Math.sin(now / 90)) * 3} rx="1.5" fill={glow} />;
    case 'flat': return <rect x="45.5" y="66.5" width="9" height="2" rx="1" fill={glow} />;
    case 'wobble': return <path d="M43 67 q2 -2 4 0 t4 0 t4 0 t3 0" stroke={glow} strokeWidth="1.8" fill="none" strokeLinecap="round" />;
    case 'talk': return <rect x="46.5" y={66 - level * 3} width="7" height={1.8 + level * 6} rx="1.8" fill={glow} />;
    default: return <rect x="46.5" y="66" width="7" height="1.9" rx="1" fill={glow} opacity="0.9" />;
  }
}

function Arm({ side, deg }) {
  const s = side === 'L' ? { x: 19, y: 61 } : { x: 81, y: 61 };
  const h = hand(side, deg);
  return (
    <g>
      <line x1={s.x} y1={s.y} x2={h.x} y2={h.y} stroke={C.a} strokeWidth="5" strokeLinecap="round" />
      <circle cx={h.x} cy={h.y} r="3.6" fill={C.a2} />
    </g>
  );
}

// ------------------------------------------------------------------ the companion

export default function Chotuu({ mood = 'idle', size = 56, className = '', interactive = true }) {
  const uid = useId().replace(/:/g, '');
  const ref = useRef(null);
  const [now, setNow] = useState(() => performance.now());
  const [look, setLook] = useState({ x: 0, y: 0 });
  const [blink, setBlink] = useState(false);
  const [level, setLevel] = useState(0);
  const [act, setAct] = useState(null); // { def, p, start }
  const recent = useRef([]);
  const pokes = useRef([]);
  const moodSince = useRef({ mood, at: performance.now() });
  const calm = reducedMotion();

  if (moodSince.current.mood !== mood) moodSince.current = { mood, at: performance.now() };

  // animation clock (~30 fps), paused when the tab is hidden or motion is reduced
  useEffect(() => {
    if (calm) return undefined;
    let frame, last = 0;
    const tick = (t) => {
      if (t - last > 33 && !document.hidden) { last = t; setNow(t); }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [calm]);

  // eyes follow the pointer
  useEffect(() => {
    let frame = 0;
    const onMove = (e) => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const box = ref.current?.getBoundingClientRect();
        if (!box) return;
        const dx = e.clientX - (box.left + box.width / 2), dy = e.clientY - (box.top + box.height / 2);
        const dist = Math.hypot(dx, dy) || 1, reach = Math.min(1, dist / 400);
        setLook({ x: (dx / dist) * 3.6 * reach, y: (dy / dist) * 2.8 * reach });
      });
    };
    window.addEventListener('pointermove', onMove);
    return () => { window.removeEventListener('pointermove', onMove); cancelAnimationFrame(frame); };
  }, []);

  // blinking
  useEffect(() => {
    if (calm) return undefined;
    let timer;
    const schedule = () => { timer = setTimeout(() => { setBlink(true); setTimeout(() => setBlink(false), 130); schedule(); }, 2400 + Math.random() * 3800); };
    schedule();
    return () => clearTimeout(timer);
  }, [calm]);

  useEffect(() => onLevel(setLevel), []);

  // finish acts; idle acts stop as soon as the conversation needs him
  const actT = act ? (now - act.start) / (act.def.dur / act.p.spdF) : 0;
  useEffect(() => {
    if (act && actT >= 1) setAct(null);
  }, [act, actT]);
  useEffect(() => {
    if (act && mood !== 'idle' && ![FALL.id, GRUMPY.id].includes(act.def.id)) setAct(null);
  }, [mood, act]);

  // the shenanigan scheduler
  useEffect(() => {
    if (calm || !interactive || mood !== 'idle' || act) return undefined;
    const timer = setTimeout(() => {
      const def = chooseAct(currentTheme(), recent.current);
      recent.current = [def.id, ...recent.current].slice(0, 8);
      setAct({ def, p: randomParams(def), start: performance.now() });
    }, 3200 + Math.random() * 6500);
    return () => clearTimeout(timer);
  }, [mood, act, calm, interactive]);

  const start = (def, extra = {}) => setAct({ def, p: { ...randomParams(def), mirror: false, spdF: 1, ...extra }, start: performance.now() });

  // Console/testing hook: window.__chotuuPlay('kite') — performs any act on demand
  useEffect(() => {
    if (!interactive) return undefined;
    window.__chotuuPlay = (id) => {
      const def = [...ACTS, FALL, GRUMPY, PET].find(a => a.id === id);
      if (def) start(def);
      return def ? def.dur : null;
    };
    window.__chotuuActs = () => ACTS.map(a => a.id);
    return () => { delete window.__chotuuPlay; delete window.__chotuuActs; };
  });

  const poke = () => {
    unlockAudio();
    if (calm) { setBlink(true); setTimeout(() => setBlink(false), 300); return; }
    const t = Date.now();
    pokes.current = [...pokes.current.filter(x => t - x < 4000), t];
    if (pokes.current.length >= 3) {
      pokes.current = [];
      start(GRUMPY);
      say('user.spam');
      return;
    }
    start(FALL);
    if (Math.random() < 0.35) say('task.error');
  };

  const petTimer = useRef(null);
  const onEnter = () => {
    clearTimeout(petTimer.current);
    petTimer.current = setTimeout(() => { if (mood === 'idle' && !act) start(PET); }, 1100);
  };
  const onLeave = () => clearTimeout(petTimer.current);

  // ---- pose for this frame: idle breathing → mood → act
  const sinceMood = now - moodSince.current.at;
  let pose = {
    x: 0, y: calm ? 0 : 0.9 * Math.sin(now / 700), rot: 0, sx: 1, sy: 1,
    armL: 33 + (calm ? 0 : 3 * Math.sin(now / 1300)), armR: 33 + (calm ? 0 : 3 * Math.sin(now / 1300 + 1)),
    footL: 0, footR: 0, antenna: calm ? 0 : 4 * Math.sin(now / 900), eyes: 'look', mouth: 'rest',
  };
  if (mood === 'listening') pose = { ...pose, rot: 6, gaze: { x: 3.2, y: 2.4 }, blush: true, armR: 50 };
  if (mood === 'thinking') pose = { ...pose, gaze: { x: 2.6, y: -2.8 }, armR: 166 + 6 * Math.sin(now / 140), rot: -4, mouth: 'flat' };
  if (mood === 'speaking') pose = { ...pose, mouth: 'talk' };
  if (mood === 'happy') {
    const k = Math.min(1, sinceMood / 900);
    pose = { ...pose, y: -12 * Math.sin(Math.PI * k), eyes: 'happy', mouth: 'grin', armL: 150, armR: 150, blush: true };
  }
  if (mood === 'error') pose = { ...pose, x: sinceMood < 600 ? 2.5 * Math.sin(sinceMood / 30) : 0, eyes: 'flat', mouth: 'flat', sweat: true };
  if (mood === 'sleep') pose = { ...pose, eyes: 'closed', y: 2, rot: 4, armL: 20, armR: 20 };
  if (act) pose = { ...pose, ...act.def.pose(Math.min(1, actT), act.p) };

  const dirGaze = EYE_DIRS[pose.eyes];
  const gaze = pose.gaze || dirGaze || (mood === 'sleep' ? { x: 0, y: 0 } : look);
  const eyeKind = dirGaze ? 'look' : blink && pose.eyes === 'look' ? 'closed' : pose.eyes;
  const talkLevel = mood === 'speaking' && !calm ? Math.max(level, 0.35 + 0.3 * Math.sin(now / 70) * Math.sin(now / 190)) : level;
  const mouthKind = level > 0.05 && pose.mouth === 'rest' ? 'talk' : pose.mouth;

  const mirror = act?.p.mirror;
  const t = Math.min(1, actT);
  const body = `translate(${pose.x} ${pose.y}) translate(50 88) rotate(${pose.rot}) scale(${pose.sx} ${pose.sy}) translate(-50 -88)`;

  return (
    <svg
      ref={ref}
      className={`chotuu shrink-0 ${interactive ? 'cursor-pointer' : ''} ${className}`}
      data-mood={mood}
      data-act={act?.def.id || ''}
      width={size}
      height={(size * 100) / 88}
      viewBox="6 0 88 100"
      role={interactive ? 'button' : 'img'}
      tabIndex={interactive ? 0 : undefined}
      aria-label={LABELS[mood]}
      onPointerDown={interactive ? poke : undefined}
      onKeyDown={interactive ? (e) => (e.key === 'Enter' || e.key === ' ') && poke() : undefined}
      onPointerEnter={interactive ? onEnter : undefined}
      onPointerLeave={interactive ? onLeave : undefined}
      style={{ overflow: 'visible', touchAction: 'manipulation' }}
    >
      <defs>
        <radialGradient id={`skin-${uid}`} cx="35%" cy="30%" r="80%">
          <stop offset="0%" stopColor={C.a2} />
          <stop offset="100%" stopColor={C.a} />
        </radialGradient>
      </defs>

      <g transform={mirror ? 'translate(100 0) scale(-1 1)' : undefined}>
        {/* ground shadow shrinks as he jumps */}
        <ellipse cx={50 + pose.x} cy="97" rx={Math.max(10, 27 + pose.y * 0.6)} ry="4" fill={C.ink} opacity={0.12} />

        <g transform={body}>
          {/* feet */}
          <ellipse cx="38" cy="88" rx="7" ry="4" fill={C.a} transform={`rotate(${pose.footL} 40 84)`} />
          <ellipse cx="62" cy="88" rx="7" ry="4" fill={C.a} transform={`rotate(${-pose.footR} 60 84)`} />

          {/* antenna */}
          <g transform={`rotate(${pose.antenna} 50 24)`}>
            <line x1="50" y1="24" x2="50" y2="11" stroke={C.a} strokeWidth="3" strokeLinecap="round" />
            <circle className="chotuu-spark" cx="50" cy="9" r="4.2" fill={C.a2} />
          </g>

          {/* body, visor, face */}
          <rect x="15" y="22" width="70" height="66" rx="30" fill={`url(#skin-${uid})`} />
          <rect x="23" y="38" width="54" height="36" rx="17" fill={C.code} />
          <Eyes kind={eyeKind} gaze={gaze} now={now} />
          <Mouth kind={mouthKind} level={talkLevel} now={now} />
          {pose.blush && <g fill={C.a2} opacity="0.3"><circle cx="27" cy="67" r="4" /><circle cx="73" cy="67" r="4" /></g>}
          {pose.sweat && <path d="M82 30 q4 6 0 9 q-4 -3 0 -9" fill="#7FC8F8" opacity="0.9" />}

          {/* arms (crossed when grumpy) */}
          {pose.crossArms ? (
            <g stroke={C.a} strokeWidth="5" strokeLinecap="round">
              <line x1="19" y1="62" x2="66" y2="78" />
              <line x1="81" y1="62" x2="34" y2="78" />
            </g>
          ) : (
            <>
              <Arm side="L" deg={pose.armL} />
              <Arm side="R" deg={pose.armR} />
            </>
          )}

          {act?.def.fx?.(t, act.p, pose)}
        </g>

        {act?.def.world?.(t, act.p, pose)}

        {mood === 'thinking' && !act && (
          <g>
            {[0, 1, 2].map(i => {
              const a = now / 260 + (i * Math.PI * 2) / 3;
              return <circle key={i} cx={50 + 44 * Math.cos(a)} cy={52 + 40 * Math.sin(a)} r={2.6 - i * 0.5} fill={i % 2 ? C.a2 : C.a} />;
            })}
          </g>
        )}
        {mood === 'sleep' && !calm && (
          <text x={78 + 6 * ((now / 2400) % 1)} y={20 - 16 * ((now / 2400) % 1)} fontSize="13" fontWeight="700" fill={C.faint} opacity={1 - ((now / 2400) % 1)}>z</text>
        )}
      </g>
    </svg>
  );
}

export const ACT_COUNT = ACTS.length;
