// Chotuu's shenanigans. Each act is a pure function of t (0 → 1 over its duration) and random params p,
// so every run differs (speed, side, props, colours, counts). Coordinates: character space, body ~x15-85 y22-86.

import React from 'react';

export const C = {
  a: 'rgb(var(--c-accent))',
  a2: 'rgb(var(--c-accent2))',
  ink: 'rgb(var(--c-ink))',
  soft: 'rgb(var(--c-soft))',
  faint: 'rgb(var(--c-faint))',
  code: 'rgb(var(--c-code))',
  surface: 'rgb(var(--c-surface))',
};
const TRUCK = ['#D1006F', '#FFB400', '#00A3A3', '#1B3FA0', '#C1121F', '#2E8B57'];

export const sin = (t, f = 1, ph = 0) => Math.sin((t * f + ph) * Math.PI * 2);
export const env = (t, a = 0.12) => Math.max(0, Math.min(1, t / a, (1 - t) / a));
const lerp = (a, b, t) => a + (b - a) * t;
const clamp01 = (t) => Math.max(0, Math.min(1, t));
const seg = (t, a, b) => clamp01((t - a) / (b - a)); // progress of t within [a, b]
const easeOut = (t) => 1 - (1 - t) ** 3;
const easeInOut = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
const pick = (arr, r) => arr[Math.floor(r * arr.length) % arr.length];

// Hand position for an arm angle: degrees away from hanging straight down (0 = down, 180 = straight up)
export function hand(side, deg, len = 16) {
  const r = (deg * Math.PI) / 180;
  return side === 'L'
    ? { x: 19 - len * Math.sin(r), y: 61 + len * Math.cos(r) }
    : { x: 81 + len * Math.sin(r), y: 61 + len * Math.cos(r) };
}

// ------------------------------------------------------------------ small props

const Steam = ({ x, y, t }) => (
  <g stroke={C.faint} strokeWidth="1.4" fill="none" strokeLinecap="round" opacity={0.7}>
    {[0, 1].map(i => (
      <path key={i} d={`M${x + i * 4 - 2} ${y - 2 - ((t * 30 + i * 6) % 10)} q2 -3 0 -6 q-2 -3 0 -6`} opacity={1 - ((t * 3 + i * 0.4) % 1)} />
    ))}
  </g>
);
const Cup = ({ x, y }) => (
  <g>
    <path d={`M${x - 6} ${y - 6} h12 l-2 9 h-8 z`} fill="#F4EDE4" stroke="#8B5A2B" strokeWidth="1" />
    <rect x={x - 5.2} y={y - 5.4} width="10.4" height="2.2" fill="#B5651D" />
    <path d={`M${x + 6} ${y - 4} q4 1 0 5`} fill="none" stroke="#8B5A2B" strokeWidth="1.2" />
  </g>
);
const Note = ({ x, y, o = 1, c = C.a2 }) => (
  <g fill={c} opacity={o}>
    <ellipse cx={x} cy={y} rx="2.6" ry="2" transform={`rotate(-20 ${x} ${y})`} />
    <rect x={x + 1.8} y={y - 10} width="1.2" height="10" />
    <path d={`M${x + 3} ${y - 10} q5 2 4 6`} stroke={c} strokeWidth="1.2" fill="none" />
  </g>
);
const Heart = ({ x, y, s = 1, o = 1, c = '#E8456B' }) => (
  <path d={`M${x} ${y + 3 * s} l${-5 * s} ${-5 * s} a${2.8 * s} ${2.8 * s} 0 0 1 ${5 * s} ${-3.6 * s} a${2.8 * s} ${2.8 * s} 0 0 1 ${5 * s} ${3.6 * s} z`} fill={c} opacity={o} />
);
const Star = ({ x, y, r = 3, c = '#FFD166', o = 1, rot = 0 }) => {
  const pts = Array.from({ length: 10 }, (_, i) => {
    const a = (Math.PI / 5) * i + (rot * Math.PI) / 180;
    const rr = i % 2 ? r * 0.45 : r;
    return `${x + rr * Math.sin(a)},${y - rr * Math.cos(a)}`;
  }).join(' ');
  return <polygon points={pts} fill={c} opacity={o} />;
};
const Floaters = ({ t, n = 3, x = 50, y = 10, render }) => (
  <>
    {Array.from({ length: n }, (_, i) => {
      const k = (t * 1.6 + i / n) % 1;
      return <g key={i}>{render(x + sin(k, 1, i * 0.3) * 8, y - k * 30, 1 - k, i)}</g>;
    })}
  </>
);
const Dust = ({ t, x = 50, y = 92 }) => (
  <g fill={C.faint} opacity={Math.max(0, 0.6 - t)}>
    {[-1, 1].map(s => (
      <circle key={s} cx={x + s * (10 + t * 26)} cy={y - t * 4} r={3 + t * 4} />
    ))}
  </g>
);

// ------------------------------------------------------------------ the acts

export const ACTS = [
  {
    id: 'sip-chai', dur: 5200, weight: { chai: 4 },
    pose: (t) => {
      const lift = env(t, 0.22);
      const sipping = t > 0.32 && t < 0.68;
      return { armR: 35 + 92 * lift, eyes: sipping ? 'happy' : 'look', mouth: sipping ? 'o' : 'smile', blush: sipping, rot: sipping ? -3 : 0 };
    },
    fx: (t, p, pose) => { const h = hand('R', pose.armR); return <><Cup x={h.x - 1} y={h.y - 1} /><Steam x={h.x - 1} y={h.y - 8} t={t} /></>; },
  },
  {
    id: 'wave', dur: 3000,
    pose: (t, p) => ({ armR: 145 + 22 * sin(t, 3 + p.n % 2) * env(t), eyes: 'happy', mouth: 'smile', rot: 3 * sin(t, 1.5) }),
  },
  {
    id: 'stretch-yawn', dur: 4200,
    pose: (t) => {
      const e = env(t, 0.25);
      const yawn = t > 0.3 && t < 0.72;
      return { armL: 35 + 135 * e, armR: 35 + 135 * e, sy: 1 + 0.07 * e, sx: 1 - 0.03 * e, eyes: yawn ? 'closed' : 'look', mouth: yawn ? 'big' : 'rest' };
    },
  },
  {
    id: 'dance', dur: 5600,
    pose: (t, p) => ({
      rot: 9 * sin(t, 2 * p.spdF), y: -3.5 * Math.abs(sin(t, 4 * p.spdF)), armL: 120 + 40 * sin(t, 2 * p.spdF), armR: 120 - 40 * sin(t, 2 * p.spdF),
      footL: 20 * Math.max(0, sin(t, 4)), footR: 20 * Math.max(0, -sin(t, 4)), eyes: 'happy', mouth: 'grin',
    }),
    fx: (t) => <Floaters t={t} n={3} x={50} y={4} render={(x, y, o, i) => <Note x={x + (i - 1) * 16} y={y} o={o} c={i % 2 ? C.a : C.a2} />} />,
  },
  {
    id: 'bounce', dur: 3400,
    pose: (t, p) => {
      const hops = 2 + (p.n % 3);
      const k = Math.abs(sin(t, hops / 2));
      const land = 1 - k;
      return { y: -14 * k * env(t, 0.08), sy: 1 - 0.1 * land * land * env(t), sx: 1 + 0.08 * land * land * env(t), armL: 60 + 60 * k, armR: 60 + 60 * k, eyes: 'happy', mouth: 'o' };
    },
  },
  {
    id: 'backflip', dur: 2600,
    pose: (t) => {
      const k = seg(t, 0.2, 0.8);
      return { rot: -360 * easeInOut(k), y: -26 * Math.sin(Math.PI * k), armL: 150 * Math.sin(Math.PI * k) + 35, armR: 150 * Math.sin(Math.PI * k) + 35, eyes: k > 0 && k < 1 ? 'wide' : 'happy', mouth: 'o', sy: t > 0.8 && t < 0.9 ? 0.88 : 1 };
    },
    fx: (t) => (t > 0.8 ? <Dust t={seg(t, 0.8, 1)} /> : null),
  },
  {
    id: 'kite', dur: 6400, weight: { truck: 3 },
    pose: (t) => ({ armR: 150 + 8 * sin(t, 2), eyes: 'up', mouth: 'smile', rot: -3 + 2 * sin(t, 1) }),
    world: (t, p, pose) => {
      const h = hand('R', pose.armR);
      const kx = 118 + 6 * sin(t, 1.3), ky = -28 + 5 * sin(t, 1.7);
      const [c1, c2] = [pick(TRUCK, p.r1), pick(TRUCK, p.r2)];
      return (
        <g opacity={env(t, 0.1)}>
          <path d={`M${h.x} ${h.y} Q ${(h.x + kx) / 2 + 8} ${(h.y + ky) / 2 + 14} ${kx} ${ky + 7}`} stroke={C.faint} strokeWidth="0.8" fill="none" />
          <g transform={`rotate(${8 * sin(t, 1.3)} ${kx} ${ky})`}>
            <polygon points={`${kx},${ky - 9} ${kx + 7},${ky} ${kx},${ky + 9} ${kx - 7},${ky}`} fill={c1} />
            <polygon points={`${kx},${ky - 9} ${kx + 7},${ky} ${kx},${ky}`} fill={c2} />
            <path d={`M${kx} ${ky + 9} q-4 5 0 9 q4 4 0 8`} stroke={c2} strokeWidth="1.4" fill="none" />
          </g>
        </g>
      );
    },
  },
  {
    id: 'cricket', dur: 4200, mirror: false,
    pose: (t) => {
      const swing = seg(t, 0.42, 0.52);
      const back = seg(t, 0.1, 0.35);
      return { armR: swing > 0 ? lerp(140, -20, easeOut(swing)) : lerp(35, 140, back), armL: 60, eyes: 'right', mouth: swing > 0.9 ? 'grin' : 'flat', rot: swing > 0 ? 6 : -4 };
    },
    fx: (t, p, pose) => {
      const h = hand('R', pose.armR);
      const r = pose.armR - 90;
      return <rect x={h.x - 1.8} y={h.y - 2} width="3.6" height="20" rx="1.6" fill="#D9B382" stroke="#8B5A2B" strokeWidth="0.8" transform={`rotate(${r + 180} ${h.x} ${h.y})`} />;
    },
    world: (t) => {
      const inK = seg(t, 0.2, 0.47);
      const outK = seg(t, 0.48, 0.85);
      const bx = outK > 0 ? lerp(98, -30, outK) : lerp(140, 98, inK);
      const by = outK > 0 ? lerp(66, -40, outK) - 30 * Math.sin(Math.PI * outK) : 70 - 6 * Math.sin(Math.PI * inK);
      return (
        <g>
          {t > 0.2 && t < 0.86 && <circle cx={bx} cy={by} r="3" fill="#C1121F" />}
          {t > 0.55 && <text x="60" y={-6 - 8 * seg(t, 0.55, 1)} fontSize="12" fontWeight="800" fill={C.a} opacity={env(seg(t, 0.55, 1), 0.2)}>6!</text>}
        </g>
      );
    },
  },
  {
    id: 'read', dur: 6000,
    pose: (t) => ({ armL: 85 * env(t, 0.15) + 35 * (1 - env(t, 0.15)), armR: 85 * env(t, 0.15) + 35 * (1 - env(t, 0.15)), eyes: 'down', mouth: 'rest', rot: 2 * sin(t, 0.5) }),
    fx: (t) => {
      const o = env(t, 0.15);
      const flip = seg(t, 0.48, 0.58);
      return (
        <g opacity={o}>
          <path d="M30 70 l20 -4 l20 4 v14 l-20 -4 l-20 4 z" fill="#F5F0E6" stroke={C.a} strokeWidth="1" />
          <line x1="50" y1="66" x2="50" y2="80" stroke={C.a} strokeWidth="1" />
          {[0, 1, 2].map(i => <line key={i} x1="34" y1={72 + i * 3} x2="46" y2={70 + i * 3} stroke={C.faint} strokeWidth="0.8" />)}
          {flip > 0 && flip < 1 && <path d={`M50 66 q${8 - 16 * flip} -4 ${20 - 40 * flip} 4 v12 l${-20 + 40 * flip} -4 z`} fill="#FFFDF8" stroke={C.a} strokeWidth="0.8" />}
        </g>
      );
    },
  },
  {
    id: 'laptop', dur: 5600,
    pose: (t) => ({ armL: 70 + 6 * sin(t, 9), armR: 70 + 6 * sin(t, 11, 0.3), eyes: 'down', mouth: 'flat', y: 1 }),
    fx: (t) => (
      <g opacity={env(t, 0.12)}>
        <rect x="32" y="64" width="36" height="18" rx="2" fill={C.code} stroke={C.a2} strokeWidth="1" />
        <rect x="28" y="82" width="44" height="4" rx="1.5" fill={C.faint} />
        {[0, 1, 2].map(i => <rect key={i} x="36" y={68 + i * 4} width={6 + ((t * 40 + i * 7) % 18)} height="1.6" fill={C.a2} opacity="0.8" />)}
      </g>
    ),
  },
  {
    id: 'headphones', dur: 6000,
    pose: (t, p) => ({ rot: 6 * sin(t, 1.5 * p.spdF), y: -1.5 * Math.abs(sin(t, 3)), eyes: 'closed', mouth: 'smile', armL: 45 + 15 * sin(t, 3), armR: 45 - 15 * sin(t, 3) }),
    fx: (t) => (
      <g opacity={env(t, 0.1)}>
        <path d="M16 46 q34 -40 68 0" stroke={C.ink} strokeWidth="3" fill="none" />
        <rect x="10" y="42" width="9" height="16" rx="4" fill={C.a} />
        <rect x="81" y="42" width="9" height="16" rx="4" fill={C.a} />
      </g>
    ),
    world: (t) => <Floaters t={t} n={2} x={92} y={30} render={(x, y, o) => <Note x={x} y={y} o={o} />} />,
  },
  {
    id: 'shades', dur: 5000,
    pose: (t) => ({ rot: -6 * env(t, 0.2), armL: 15, armR: 15, eyes: 'look', mouth: 'grin' }),
    fx: (t) => {
      const drop = easeOut(seg(t, 0, 0.25));
      const lift = seg(t, 0.85, 1);
      const y = lerp(-30, 48, drop) - lift * 40;
      return (
        <g opacity={1 - lift}>
          <rect x="30" y={y} width="17" height="9" rx="3" fill="#111" />
          <rect x="53" y={y} width="17" height="9" rx="3" fill="#111" />
          <rect x="46" y={y + 2} width="8" height="2" fill="#111" />
          <rect x="33" y={y + 1.5} width="5" height="2" rx="1" fill="#fff" opacity="0.5" />
        </g>
      );
    },
  },
  {
    id: 'umbrella', dur: 6200, weight: { monsoon: 5, default: 0.4 },
    pose: (t) => ({ armL: 158, eyes: 'up', mouth: 'smile', rot: 2 * sin(t, 1) }),
    fx: (t, p, pose) => {
      const h = hand('L', pose.armL);
      return (
        <g opacity={env(t, 0.1)}>
          <line x1={h.x} y1={h.y} x2={50} y2={-14} stroke={C.ink} strokeWidth="1.6" />
          <path d="M14 -6 Q50 -44 86 -6 Q77 -12 68 -6 Q59 -12 50 -6 Q41 -12 32 -6 Q23 -12 14 -6 z" fill={C.a} />
        </g>
      );
    },
    world: (t) => (
      <g stroke="#7AA7D9" strokeWidth="1.2" opacity={env(t, 0.1) * 0.8}>
        {Array.from({ length: 9 }, (_, i) => {
          const x = -20 + i * 17 + (i % 2) * 6;
          const y = ((t * 220 + i * 37) % 130) - 40;
          return x > 10 && x < 90 && y > -12 ? null : <line key={i} x1={x} y1={y} x2={x - 2} y2={y + 6} />;
        })}
      </g>
    ),
  },
  {
    id: 'samosa', dur: 5400,
    pose: (t) => {
      const lift = env(t, 0.18);
      const chewing = t > 0.3 && t < 0.85;
      return { armR: 35 + 80 * lift, eyes: chewing ? 'happy' : 'look', mouth: chewing ? 'chew' : 'o', blush: chewing };
    },
    fx: (t, p, pose) => {
      const h = hand('R', pose.armR);
      const bites = (t > 0.35) + (t > 0.55) + (t > 0.75);
      const s = 1 - bites * 0.28;
      if (s <= 0.2) return null;
      return <polygon points={`${h.x},${h.y - 9 * s} ${h.x + 8 * s},${h.y + 4 * s} ${h.x - 8 * s},${h.y + 4 * s}`} fill="#E0A33A" stroke="#9A6516" strokeWidth="1" />;
    },
  },
  {
    id: 'balloon', dur: 6000,
    pose: (t) => ({ armL: 160, eyes: t > 0.84 && t < 0.95 ? 'wide' : 'up', mouth: t > 0.84 && t < 0.95 ? 'o' : 'smile' }),
    world: (t, p, pose) => {
      const h = hand('L', pose.armL);
      const bx = 4 + 4 * sin(t, 1.2), by = -24 + 3 * sin(t, 0.9);
      const c = pick(TRUCK, p.r1);
      if (t > 0.85) {
        const k = seg(t, 0.85, 1);
        return <g stroke={c} strokeWidth="1.5" opacity={1 - k}>{[0, 60, 120, 180, 240, 300].map(a => (
          <line key={a} x1={bx + 6 * k * Math.cos(a)} y1={by + 6 * k * Math.sin(a)} x2={bx + 14 * k * Math.cos(a)} y2={by + 14 * k * Math.sin(a)} />
        ))}</g>;
      }
      return (
        <g>
          <path d={`M${h.x} ${h.y} Q ${h.x - 6} ${(h.y + by) / 2} ${bx} ${by + 11}`} stroke={C.faint} strokeWidth="0.8" fill="none" />
          <ellipse cx={bx} cy={by} rx="9" ry="11" fill={c} />
          <ellipse cx={bx - 3} cy={by - 4} rx="2" ry="3" fill="#fff" opacity="0.5" />
        </g>
      );
    },
  },
  {
    id: 'bubble-gum', dur: 4600,
    pose: (t) => ({ eyes: t > 0.78 && t < 0.92 ? 'flat' : 'look', mouth: 'o' }),
    fx: (t) => {
      if (t < 0.75) return <circle cx="50" cy={68 + 6 * seg(t, 0.1, 0.75)} r={10 * easeOut(seg(t, 0.1, 0.75))} fill="#FF8FB8" opacity="0.85" />;
      const k = seg(t, 0.75, 1);
      return <path d="M34 60 q16 -6 32 0 q-4 10 -16 12 q-12 -2 -16 -12z" fill="#FF8FB8" opacity={0.9 * (1 - k)} />;
    },
  },
  {
    id: 'fly-chase', dur: 5600,
    pose: (t, p) => {
      const clap = seg(t, 0.68, 0.78);
      const fx = 50 + 40 * Math.cos(t * 9), fy = 20 + 18 * Math.sin(t * 13);
      return { gaze: { x: Math.max(-3.6, Math.min(3.6, (fx - 50) / 10)), y: Math.max(-2.8, Math.min(2.8, (fy - 54) / 14)) }, armL: clap > 0 ? 100 - 60 * (1 - Math.abs(1 - 2 * clap)) : 40, armR: clap > 0 ? 100 - 60 * (1 - Math.abs(1 - 2 * clap)) : 40, eyes: t > 0.8 ? 'flat' : 'look', mouth: t > 0.8 ? 'flat' : 'o' };
    },
    world: (t) => {
      const escape = seg(t, 0.78, 1);
      const x = 50 + 40 * Math.cos(t * 9) + escape * 90, y = 20 + 18 * Math.sin(t * 13) - escape * 60;
      return (
        <g>
          <circle cx={x} cy={y} r="1.6" fill={C.ink} />
          <ellipse cx={x - 1.5} cy={y - 2} rx="2" ry={1 + Math.abs(sin(t, 30))} fill={C.faint} opacity="0.7" />
          <ellipse cx={x + 1.5} cy={y - 2} rx="2" ry={1 + Math.abs(sin(t, 30, 0.3))} fill={C.faint} opacity="0.7" />
        </g>
      );
    },
  },
  {
    id: 'butterfly', dur: 6400,
    pose: (t) => ({ eyes: 'up', mouth: t > 0.3 && t < 0.75 ? 'smile' : 'o', antenna: -4 * sin(t, 3) * env(t) }),
    world: (t, p) => {
      const arrive = easeOut(seg(t, 0, 0.3)), leave = seg(t, 0.75, 1);
      const x = lerp(140, 50, arrive) + leave * -100, y = lerp(-30, 4, arrive) - leave * 50;
      const flap = Math.abs(sin(t, t > 0.3 && t < 0.75 ? 2 : 8));
      const c = pick(TRUCK, p.r1);
      return (
        <g>
          <ellipse cx={x - 3} cy={y} rx={3.6 * flap + 0.6} ry="3.2" fill={c} />
          <ellipse cx={x + 3} cy={y} rx={3.6 * flap + 0.6} ry="3.2" fill={c} />
          <rect x={x - 0.6} y={y - 3} width="1.2" height="6" fill={C.ink} />
        </g>
      );
    },
  },
  {
    id: 'paper-plane', dur: 5200,
    pose: (t) => {
      const wind = seg(t, 0.05, 0.25), throwK = seg(t, 0.25, 0.32);
      return { armR: throwK > 0 ? lerp(170, 70, throwK) : lerp(35, 170, wind), gaze: t > 0.32 ? { x: -3, y: -1.5 } : undefined, eyes: 'look', mouth: t > 0.32 ? 'o' : 'smile' };
    },
    world: (t) => {
      if (t < 0.3) return null;
      const k = seg(t, 0.3, 1);
      const x = lerp(96, -40, k) + 10 * Math.sin(k * 6), y = 50 - 70 * k + 18 * Math.sin(k * 9);
      const rot = 180 + 25 * Math.cos(k * 9);
      return <polygon points={`${x},${y} ${x + 12},${y - 4} ${x + 12},${y + 4}`} fill="#FFFFFF" stroke={C.soft} strokeWidth="0.8" transform={`rotate(${rot - 180} ${x} ${y})`} />;
    },
  },
  {
    id: 'magic-wand', dur: 4800,
    pose: (t) => ({ armR: 130 + 25 * sin(t, 2), eyes: 'star', mouth: 'grin' }),
    fx: (t, p, pose) => {
      const h = hand('R', pose.armR);
      return <line x1={h.x} y1={h.y} x2={h.x + 10} y2={h.y - 10} stroke={C.ink} strokeWidth="1.8" strokeLinecap="round" />;
    },
    world: (t, p, pose) => {
      const h = hand('R', pose.armR);
      return Array.from({ length: 6 }, (_, i) => {
        const k = (t * 2 + i / 6) % 1;
        return <Star key={i} x={h.x + 10 + 14 * k * Math.cos(i * 2)} y={h.y - 10 - 14 * k * Math.sin(i * 2 + 1)} r={3 * (1 - k)} c={i % 2 ? '#FFD166' : C.a2} rot={k * 180} />;
      });
    },
  },
  {
    id: 'idea', dur: 3800,
    pose: (t) => ({ armR: 160, eyes: t > 0.25 ? 'wide' : 'up', mouth: t > 0.25 ? 'grin' : 'o', y: t > 0.25 && t < 0.4 ? -4 : 0 }),
    world: (t) => {
      const pop = easeOut(seg(t, 0.25, 0.35));
      if (!pop) return null;
      return (
        <g transform={`translate(50 -20) scale(${pop})`} opacity={1 - seg(t, 0.85, 1)}>
          <circle r="11" fill="#FFD166" opacity="0.25" />
          <circle r="7" fill="#FFE08A" />
          <rect x="-3" y="6" width="6" height="4" rx="1" fill={C.faint} />
          {[0, 1, 2, 3, 4].map(i => <line key={i} x1={14 * Math.cos(i * 0.6 - 2.8)} y1={14 * Math.sin(i * 0.6 - 2.8)} x2={18 * Math.cos(i * 0.6 - 2.8)} y2={18 * Math.sin(i * 0.6 - 2.8)} stroke="#FFD166" strokeWidth="1.5" />)}
        </g>
      );
    },
  },
  {
    id: 'confused', dur: 4000, mirror: false,
    pose: (t) => ({ armR: 168 + 6 * sin(t, 6), eyes: t % 0.5 < 0.25 ? 'left' : 'right', mouth: 'flat', rot: 4 * sin(t, 1) }),
    world: (t) => <text x="76" y={-4 - 6 * seg(t, 0, 0.3)} fontSize="18" fontWeight="800" fill={C.a} opacity={env(t, 0.15)}>?</text>,
  },
  {
    id: 'love', dur: 3800,
    pose: () => ({ eyes: 'heart', mouth: 'smile', blush: true, armL: 60, armR: 60 }),
    world: (t) => <Floaters t={t} n={3} x={50} y={8} render={(x, y, o, i) => <Heart x={x + (i - 1) * 14} y={y} o={o} s={0.9} />} />,
  },
  {
    id: 'selfie', dur: 4600,
    pose: (t) => ({ armR: 155, eyes: t > 0.45 && t < 0.6 ? 'happy' : 'wink', mouth: 'grin', rot: -6 }),
    fx: (t, p, pose) => {
      const h = hand('R', pose.armR);
      return <rect x={h.x - 4} y={h.y - 8} width="8" height="13" rx="1.6" fill={C.code} stroke={C.ink} strokeWidth="0.8" />;
    },
    world: (t, p, pose) => {
      const k = seg(t, 0.45, 0.6);
      if (!k || k >= 1) return null;
      const h = hand('R', pose.armR);
      return <circle cx={h.x} cy={h.y - 2} r={10 + 30 * k} fill="#fff" opacity={0.8 * (1 - k)} />;
    },
  },
  {
    id: 'magnifier', dur: 5200,
    pose: (t) => ({ armR: 95, eyes: 'down', mouth: 'o', rot: 6 * env(t), y: 2 }),
    fx: (t, p, pose) => {
      const h = hand('R', pose.armR);
      const lx = h.x - 18 + 6 * sin(t, 0.6), ly = h.y + 12;
      return (
        <g>
          <line x1={h.x} y1={h.y} x2={lx + 5} y2={ly - 5} stroke="#8B5A2B" strokeWidth="2.4" strokeLinecap="round" />
          <circle cx={lx} cy={ly} r="7" fill="#BFE3F2" opacity="0.45" stroke={C.ink} strokeWidth="1.6" />
        </g>
      );
    },
  },
  {
    id: 'flag', dur: 5000, mirror: false, weight: { default: 0.8 },
    pose: (t) => ({ armR: 165, eyes: 'happy', mouth: 'grin', rot: 2 * sin(t, 1) }),
    fx: (t, p, pose) => {
      const h = hand('R', pose.armR);
      const top = { x: h.x + 2, y: h.y - 26 };
      const w = 3 * sin(t, 2);
      return (
        <g>
          <line x1={h.x} y1={h.y + 2} x2={top.x} y2={top.y} stroke="#8B5A2B" strokeWidth="1.6" />
          <path d={`M${top.x} ${top.y} q9 ${w} 18 0 v12 q-9 ${-w} -18 0 z`} fill="#01411C" />
          <rect x={top.x} y={top.y} width="4.5" height="12" fill="#FFFFFF" />
          <circle cx={top.x + 11.5} cy={top.y + 6} r="3.3" fill="#FFFFFF" />
          <circle cx={top.x + 12.6} cy={top.y + 5.4} r="2.9" fill="#01411C" />
          <Star x={top.x + 14} y={top.y + 4.2} r="1.4" c="#FFFFFF" rot={-20} />
        </g>
      );
    },
  },
  {
    id: 'kick-pebble', dur: 4200,
    pose: (t) => {
      const kick = seg(t, 0.35, 0.45);
      return { footR: kick > 0 && kick < 1 ? -40 * Math.sin(Math.PI * kick) : 0, eyes: t > 0.45 ? 'right' : 'down', mouth: t > 0.45 ? 'o' : 'rest', rot: kick > 0 && kick < 1 ? -4 : 0 };
    },
    world: (t) => {
      const k = seg(t, 0.42, 1);
      const x = 62 + k * 90, y = 92 - 22 * Math.abs(Math.sin(k * Math.PI * 2.4)) * (1 - k);
      return <ellipse cx={x} cy={y} rx="3" ry="2.2" fill={C.faint} transform={`rotate(${k * 720} ${x} ${y})`} />;
    },
  },
  {
    id: 'juggle', dur: 5600,
    pose: (t) => ({ armL: 80 + 25 * sin(t, 4), armR: 80 - 25 * sin(t, 4), eyes: 'up', mouth: 'o' }),
    world: (t, p) => [0, 1, 2].map(i => {
      const k = (t * 4 + i / 3) % 1;
      const x = lerp(18, 82, k), y = 58 - 52 * Math.sin(Math.PI * k);
      return <circle key={i} cx={i % 2 ? 100 - x : x} cy={y} r="3.6" fill={pick(TRUCK, (p.r1 + i * 0.27) % 1)} opacity={env(t, 0.1)} />;
    }),
  },
  {
    id: 'yoyo', dur: 4800,
    pose: () => ({ armR: 85, eyes: 'down', mouth: 'smile' }),
    fx: (t, p, pose) => {
      const h = hand('R', pose.armR);
      const d = 4 + 22 * Math.abs(sin(t, 2));
      return (
        <g>
          <line x1={h.x} y1={h.y} x2={h.x} y2={h.y + d} stroke={C.faint} strokeWidth="0.8" />
          <circle cx={h.x} cy={h.y + d} r="4" fill={pick(TRUCK, p.r1)} />
          <circle cx={h.x} cy={h.y + d} r="1.4" fill="#fff" opacity="0.7" />
        </g>
      );
    },
  },
  {
    id: 'keepy-uppy', dur: 5800,
    pose: (t) => {
      const k = (t * 5) % 1;
      return { footR: k < 0.15 ? -30 * Math.sin((Math.PI * k) / 0.15) : 0, gaze: { x: 1.5, y: k < 0.5 ? -1 : 2.2 }, eyes: 'look', mouth: 'o', armL: 70, armR: 70 };
    },
    world: (t) => {
      const k = (t * 5) % 1;
      const y = 86 - 46 * Math.sin(Math.PI * k);
      return <g opacity={env(t, 0.08)}><circle cx="64" cy={y} r="5" fill="#FFFFFF" stroke={C.ink} strokeWidth="1" /><path d={`M61 ${y - 2} l3 2 l3 -2 M64 ${y} v3`} stroke={C.ink} strokeWidth="0.8" fill="none" /></g>;
    },
  },
  {
    id: 'dumbbells', dur: 5600,
    pose: (t) => {
      const rep = Math.abs(sin(t, 1.5));
      return { armL: 80 + 80 * rep, armR: 80 + 80 * rep, sy: 1 - 0.04 * rep, eyes: rep > 0.7 ? 'squint' : 'look', mouth: 'flat', sweat: t > 0.5 };
    },
    fx: (t, p, pose) => ['L', 'R'].map(s => {
      const h = hand(s, s === 'L' ? pose.armL : pose.armR);
      return <g key={s}><rect x={h.x - 7} y={h.y - 1.2} width="14" height="2.4" fill={C.ink} /><rect x={h.x - 9} y={h.y - 4} width="3" height="8" rx="1" fill={C.ink} /><rect x={h.x + 6} y={h.y - 4} width="3" height="8" rx="1" fill={C.ink} /></g>;
    }),
  },
  {
    id: 'sneeze', dur: 3600,
    pose: (t) => {
      const build = seg(t, 0.1, 0.55), burst = seg(t, 0.55, 0.65);
      return { rot: burst > 0 ? 10 * (1 - burst) : -6 * build, y: burst > 0 ? 2 : -2 * build, eyes: build > 0 && burst === 0 ? 'squint' : burst > 0 && burst < 1 ? 'closed' : 'look', mouth: build > 0.3 && burst === 0 ? 'o' : 'rest', antenna: burst > 0 && burst < 1 ? 20 : 0 };
    },
    world: (t) => {
      const k = seg(t, 0.55, 0.9);
      if (!k || k >= 1) return null;
      return <g fill={C.faint} opacity={0.7 * (1 - k)}>{[0, 1, 2].map(i => <circle key={i} cx={56 + k * (20 + i * 8)} cy={66 + (i - 1) * 6 * k} r={2 + k * 4} />)}</g>;
    },
  },
  {
    id: 'hiccup', dur: 4400,
    pose: (t) => {
      const hits = [0.2, 0.47, 0.74].map(h => Math.max(0, 1 - Math.abs(t - h) / 0.04));
      const k = Math.max(...hits);
      return { y: -6 * k, eyes: k > 0.3 ? 'wide' : 'look', mouth: k > 0.3 ? 'o' : 'flat', antenna: 10 * k };
    },
    world: (t) => [0.2, 0.47, 0.74].map((h, i) => {
      const k = seg(t, h, h + 0.18);
      return k > 0 && k < 1 ? <circle key={i} cx={58 + 6 * k} cy={60 - 22 * k} r={1.5 + 2.5 * k} fill="none" stroke={C.a2} strokeWidth="1" opacity={1 - k} /> : null;
    }),
  },
  {
    id: 'nap', dur: 7000,
    pose: (t) => {
      const startle = seg(t, 0.86, 0.92);
      return { rot: startle > 0 ? 0 : 6 * Math.max(0, sin(t, 1.2)), y: startle > 0 && startle < 1 ? -8 : 1, eyes: startle > 0 ? 'wide' : 'closed', mouth: startle > 0 ? 'o' : 'rest', armL: 25, armR: 25 };
    },
    world: (t) => (t < 0.85 ? <Floaters t={t} n={3} x={74} y={18} render={(x, y, o, i) => <text x={x} y={y} fontSize={7 + i * 2} fontWeight="700" fill={C.faint} opacity={o}>z</text>} /> : null),
  },
  {
    id: 'peekaboo', dur: 4000,
    pose: (t) => {
      const covered = t > 0.12 && t < 0.55;
      return { armL: covered ? 118 : lerp(35, 160, seg(t, 0.55, 0.65)) * (t < 0.9 ? 1 : 0.4), armR: covered ? 118 : lerp(35, 160, seg(t, 0.55, 0.65)) * (t < 0.9 ? 1 : 0.4), eyes: covered ? 'closed' : 'wide', mouth: covered ? 'rest' : 'grin', y: t > 0.55 && t < 0.65 ? -5 : 0 };
    },
  },
  {
    id: 'look-around', dur: 4800,
    pose: (t) => ({ armR: 150, eyes: t < 0.35 ? 'left' : t < 0.68 ? 'right' : 'up', mouth: 'rest', rot: t < 0.35 ? -4 : t < 0.68 ? 4 : 0 }),
  },
  {
    id: 'antenna-spin', dur: 3600,
    pose: (t) => ({ antenna: 720 * easeInOut(seg(t, 0.1, 0.7)), eyes: t > 0.7 ? 'spiral' : 'up', mouth: t > 0.7 ? 'flat' : 'o', rot: t > 0.7 ? 5 * sin(t, 4) : 0 }),
  },
  {
    id: 'hula-hoop', dur: 5600,
    pose: (t) => ({ rot: 6 * sin(t, 3), x: 3 * sin(t, 3), eyes: 'happy', mouth: 'grin', armL: 110, armR: 110 }),
    fx: (t) => {
      const front = sin(t, 3) > 0;
      return <ellipse cx={50 + 6 * sin(t, 3, 0.25)} cy="72" rx="42" ry="7" fill="none" stroke={C.a2} strokeWidth="3" opacity={front ? 1 : 0.35} />;
    },
  },
  {
    id: 'skateboard', dur: 5600,
    pose: (t) => ({ x: 22 * sin(t, 1) * env(t, 0.2), rot: -5 * Math.cos(t * Math.PI * 2), armL: 85, armR: 85, eyes: 'happy', mouth: 'grin', y: -3 }),
    fx: () => (
      <g>
        <rect x="26" y="90" width="48" height="4" rx="2" fill={C.a} />
        <circle cx="34" cy="96" r="2.6" fill={C.ink} />
        <circle cx="66" cy="96" r="2.6" fill={C.ink} />
      </g>
    ),
  },
  {
    id: 'meditate', dur: 6400,
    pose: (t) => ({ y: -6 * env(t, 0.2) + 1.5 * sin(t, 1), armL: 65, armR: 65, eyes: 'closed', mouth: 'smile' }),
    world: (t) => <ellipse cx="50" cy="96" rx={20 + 6 * sin(t, 1)} ry="3" fill="none" stroke={C.a2} strokeWidth="1" opacity={0.6 * env(t, 0.2)} />,
  },
  {
    id: 'tiptoe', dur: 5200,
    pose: (t) => ({ x: lerp(-20, 20, t) * env(t, 0.15), y: -2 * Math.abs(sin(t, 5)), footL: 15 * Math.max(0, sin(t, 2.5)), footR: 15 * Math.max(0, -sin(t, 2.5)), armR: 160, eyes: t % 0.4 < 0.2 ? 'left' : 'right', mouth: 'rest' }),
  },
  {
    id: 'bubbles', dur: 5000,
    pose: () => ({ armR: 105, eyes: 'up', mouth: 'o' }),
    fx: (t, p, pose) => {
      const h = hand('R', pose.armR);
      return <g><line x1={h.x} y1={h.y} x2={h.x - 6} y2={h.y - 8} stroke={C.ink} strokeWidth="1.2" /><circle cx={h.x - 8} cy={h.y - 11} r="3" fill="none" stroke={C.ink} strokeWidth="1" /></g>;
    },
    world: (t, p, pose) => {
      const h = hand('R', pose.armR);
      return Array.from({ length: 5 }, (_, i) => {
        const k = (t * 1.5 + i / 5) % 1;
        return <circle key={i} cx={h.x - 8 + 26 * k + 4 * sin(k, 2, i)} cy={h.y - 11 - 60 * k} r={2 + 3 * k} fill="none" stroke={C.a2} strokeWidth="0.9" opacity={1 - k} />;
      });
    },
  },
  {
    id: 'push-ups', dur: 5600,
    pose: (t) => {
      const k = Math.abs(sin(t, 2));
      return { rot: 70 * env(t, 0.15), y: 14 * env(t, 0.15) + 3 * k, armL: 20 + 50 * k, armR: 20 + 50 * k, eyes: 'squint', mouth: 'flat', sweat: t > 0.6 };
    },
  },
  {
    id: 'sit-swing', dur: 6000,
    pose: (t) => ({ y: 7 * env(t, 0.15), sy: 1 - 0.05 * env(t, 0.15), footL: 25 * sin(t, 2.5), footR: 25 * sin(t, 2.5, 0.5), eyes: t % 0.5 < 0.25 ? 'look' : 'happy', mouth: 'smile', armL: 20, armR: 20 }),
  },
  // ------- theme specials
  {
    id: 'repulsor', dur: 4200, weight: { jarvis: 6, default: 0.3 },
    pose: (t) => ({ armR: 92, eyes: 'wide', mouth: t > 0.5 && t < 0.7 ? 'grin' : 'flat', rot: t > 0.5 && t < 0.56 ? -5 : 0 }),
    world: (t, p, pose) => {
      const h = hand('R', pose.armR);
      const charge = seg(t, 0.15, 0.5), fire = seg(t, 0.5, 0.75);
      return (
        <g>
          <circle cx={h.x + 2} cy={h.y} r={2 + 4 * charge} fill="#7FE8FF" opacity={0.5 + 0.5 * charge * (1 - fire)} />
          {fire > 0 && fire < 1 && <rect x={h.x + 4} y={h.y - 2.5 + fire} width={70 * easeOut(fire)} height={5 - 2 * fire} rx="2.5" fill="#BDF4FF" opacity={1 - fire * 0.6} />}
        </g>
      );
    },
  },
  {
    id: 'truck-horn', dur: 4400, mirror: false, weight: { truck: 6, default: 0.3 },
    pose: (t) => ({ armL: 70 + 10 * sin(t, 2), armR: 70 - 10 * sin(t, 2), rot: 4 * sin(t, 2), eyes: 'happy', mouth: 'grin' }),
    fx: (t) => <g><circle cx="50" cy="80" r="11" fill="none" stroke={C.ink} strokeWidth="2.4" transform={`rotate(${30 * sin(t, 2)} 50 80)`} /><line x1="39" y1="80" x2="61" y2="80" stroke={C.ink} strokeWidth="1.6" transform={`rotate(${30 * sin(t, 2)} 50 80)`} /></g>,
    world: (t) => [0.25, 0.6].map((h, i) => {
      const k = seg(t, h, h + 0.25);
      return k > 0 && k < 1 ? <text key={i} x={84 + 8 * k} y={20 - 10 * k} fontSize="9" fontWeight="800" fill={TRUCK[i * 2]} opacity={1 - k}>pom pom</text> : null;
    }),
  },
  {
    id: 'hike', dur: 6000, weight: { margalla: 6, default: 0.3 },
    pose: (t) => ({ y: -2 * Math.abs(sin(t, 4)), footL: 18 * Math.max(0, sin(t, 2)), footR: 18 * Math.max(0, -sin(t, 2)), armL: 60 + 15 * sin(t, 2), eyes: 'happy', mouth: 'smile', rot: -3 }),
    fx: (t, p, pose) => { const h = hand('L', pose.armL); return <line x1={h.x} y1={h.y - 6} x2={h.x - 4} y2={h.y + 26} stroke="#8B5A2B" strokeWidth="2" strokeLinecap="round" />; },
    world: (t) => (
      <g opacity={0.5 * env(t, 0.15)}>
        {[[118, 1], [-22, 0.8], [132, 0.6]].map(([x, s], i) => (
          <polygon key={i} points={`${x - 10 * s - t * 30},92 ${x - t * 30},${92 - 30 * s} ${x + 10 * s - t * 30},92`} fill="#2F6B57" />
        ))}
      </g>
    ),
  },
  {
    id: 'calligraphy', dur: 6000, weight: { lapis: 6, default: 0.4 },
    pose: (t) => ({ armR: 60 + 8 * sin(t, 3), eyes: 'down', mouth: 'rest', rot: 3 }),
    fx: (t, p, pose) => {
      const h = hand('R', pose.armR);
      return <path d={`M${h.x} ${h.y} l7 -12 l1.5 1 z`} fill="#D4AF37" />;
    },
    world: (t) => {
      const len = 120;
      return (
        <g>
          <rect x="54" y="88" width="46" height="10" rx="1" fill="#F5F0E6" opacity={env(t, 0.1)} />
          <path d="M58 94 q6 -6 10 0 t10 0 t10 0 q4 -4 8 2" fill="none" stroke="#1F3A93" strokeWidth="1.6" strokeLinecap="round"
            strokeDasharray={len} strokeDashoffset={len * (1 - seg(t, 0.1, 0.85))} opacity={1 - seg(t, 0.9, 1)} />
        </g>
      );
    },
  },
  {
    id: 'chai-pour', dur: 5600, weight: { chai: 5, default: 0.3 },
    pose: () => ({ armR: 165, armL: 75, eyes: 'down', mouth: 'smile' }),
    fx: (t, p, pose) => {
      const hr = hand('R', pose.armR), hl = hand('L', pose.armL);
      const pouring = t > 0.2 && t < 0.8;
      return (
        <g>
          <path d={`M${hr.x - 6} ${hr.y - 4} h12 v8 q-6 4 -12 0z`} fill="#B0B7BE" stroke={C.ink} strokeWidth="0.8" />
          <path d={`M${hr.x - 6} ${hr.y} l-5 -3`} stroke="#B0B7BE" strokeWidth="2" />
          {pouring && <path d={`M${hr.x - 11} ${hr.y - 3} Q ${(hr.x + hl.x) / 2 - 8} ${(hr.y + hl.y) / 2} ${hl.x} ${hl.y - 6}`} stroke="#B5651D" strokeWidth="2" fill="none" opacity="0.9" />}
          <Cup x={hl.x} y={hl.y} />
        </g>
      );
    },
  },
];

// Pick the next act: theme specials more likely in their own theme, recent acts excluded
export function chooseAct(themeId, recent) {
  const pool = ACTS.filter(a => !recent.includes(a.id));
  const weights = pool.map(a => (a.weight ? a.weight[themeId] ?? a.weight.default ?? 1 : 1));
  let r = Math.random() * weights.reduce((s, w) => s + w, 0);
  for (let i = 0; i < pool.length; i++) {
    r -= weights[i];
    if (r <= 0) return pool[i];
  }
  return pool[pool.length - 1];
}

export function randomParams(act) {
  const spdF = 0.85 + Math.random() * 0.35;
  return {
    spdF,
    mirror: act.mirror !== false && Math.random() < 0.5,
    n: Math.floor(Math.random() * 6),
    r1: Math.random(),
    r2: Math.random(),
  };
}

// ------------------------------------------------------------------ interaction acts (not in the idle pool)

export const FALL = {
  id: 'fall', dur: 2400, mirror: false,
  pose: (t) => {
    const startle = seg(t, 0, 0.12), tip = seg(t, 0.12, 0.3), sit = seg(t, 0.3, 0.8), up = seg(t, 0.8, 1);
    let rot = 0, y = 0, sx = 1, sy = 1;
    if (startle < 1) y = -7 * Math.sin(Math.PI * startle);
    else if (tip < 1) { rot = -34 * easeOut(tip); y = 13 * tip * tip; }
    else if (sit < 1) {
      const bounce = Math.max(0, 1 - sit * 4);
      rot = lerp(-34, -16, easeOut(Math.min(1, sit * 3))); y = 12;
      sy = 1 - 0.14 * bounce; sx = 1 + 0.1 * bounce;
    } else { rot = lerp(-16, 0, easeOut(up)); y = lerp(12, 0, easeOut(up)); }
    const onFloor = tip >= 1 && sit < 1;
    return {
      rot, y, sx, sy,
      armL: startle < 1 ? 150 : onFloor ? 95 + 10 * sin(t, 3) : 60, armR: startle < 1 ? 150 : onFloor ? 95 - 10 * sin(t, 3) : 60,
      footL: onFloor ? -50 + 8 * sin(t, 5) : 0, footR: onFloor ? -45 + 8 * sin(t, 5, 0.4) : 0,
      eyes: startle < 1 ? 'wide' : onFloor ? 'spiral' : 'look', mouth: startle < 1 ? 'o' : onFloor ? 'wobble' : 'smile',
    };
  },
  world: (t) => {
    const land = seg(t, 0.3, 0.55);
    const sit = seg(t, 0.32, 0.8);
    return (
      <g>
        {land > 0 && land < 1 && <Dust t={land} y={94} />}
        {sit > 0 && sit < 1 && [0, 1, 2].map(i => {
          const a = sit * Math.PI * 4 + (i * Math.PI * 2) / 3;
          return <Star key={i} x={38 + 22 * Math.cos(a)} y={12 + 6 * Math.sin(a)} r="3.4" rot={sit * 360} />;
        })}
      </g>
    );
  },
};

export const GRUMPY = {
  id: 'grumpy', dur: 2600, mirror: false,
  pose: (t) => ({ armL: 70, armR: 70, eyes: 'flat', mouth: 'flat', rot: 3 * sin(t, 0.5), crossArms: true }),
  world: (t) => <path d="M70 18 l6 -4 l-2 6 l7 -3" stroke="#E8456B" strokeWidth="2" fill="none" opacity={env(t, 0.15)} />,
};

export const PET = {
  id: 'pet', dur: 2600,
  pose: (t) => ({ eyes: 'happy', mouth: 'smile', blush: true, rot: 4 * sin(t, 1.5), armL: 55, armR: 55 }),
  world: (t) => <Floaters t={t} n={2} x={50} y={6} render={(x, y, o, i) => <Heart x={x + (i ? 10 : -10)} y={y} o={o} s={0.8} />} />,
};
