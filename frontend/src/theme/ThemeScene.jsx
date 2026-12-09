import React from 'react';
import LiveBackground from './LiveBackground';

// Full-bleed illustrated backdrops, one per theme (all original artwork drawn in code).
// Colours come from the live theme tokens; motion is CSS (see .scene-* in index.css) and stops under reduced motion.

const Full = ({ children, viewBox = '0 0 1600 1000', align = 'xMidYMid slice', className = '' }) => (
  <svg className={`absolute inset-0 h-full w-full ${className}`} viewBox={viewBox} preserveAspectRatio={align} aria-hidden="true">{children}</svg>
);

// ------------------------------------------------------------------ Arc Reactor (original design)

function ArcReactor({ dark, busy }) {
  const glow = dark ? '#5FE3FF' : '#0279A0';
  const core = dark ? '#E9FCFF' : '#0A4F6B';
  const coils = Array.from({ length: 10 });
  const ticks = Array.from({ length: 72 });
  return (
    <>
      <Full>
        <defs>
          <radialGradient id="ar-glow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor={glow} stopOpacity={dark ? 0.55 : 0.18} />
            <stop offset="45%" stopColor={glow} stopOpacity={dark ? 0.12 : 0.05} />
            <stop offset="100%" stopColor={glow} stopOpacity="0" />
          </radialGradient>
          <pattern id="ar-grid" width="40" height="40" patternUnits="userSpaceOnUse">
            <path d="M40 0H0V40" fill="none" stroke={glow} strokeOpacity={dark ? 0.06 : 0.1} strokeWidth="1" />
          </pattern>
        </defs>
        <rect width="1600" height="1000" fill="url(#ar-grid)" />
        <g transform="translate(800 500) scale(1.05)" opacity={dark ? 0.9 : 0.75}>
          <circle r="520" fill="url(#ar-glow)" className={busy ? 'scene-pulse-fast' : 'scene-pulse'} />
          {/* outer housing + coils */}
          <circle r="300" fill="none" stroke={glow} strokeOpacity="0.35" strokeWidth="2" />
          <g className="scene-spin-slow">
            <circle r="262" fill="none" stroke={glow} strokeOpacity="0.5" strokeWidth="26" strokeDasharray="70 12" />
            {coils.map((_, i) => (
              <g key={i} transform={`rotate(${i * 36})`}>
                <rect x="-16" y="-292" width="32" height="58" rx="6" fill={dark ? '#0B2233' : '#EAF6FB'} stroke={glow} strokeWidth="2" />
                {[0, 1, 2, 3].map(k => <line key={k} x1="-12" x2="12" y1={-284 + k * 13} y2={-284 + k * 13} stroke={glow} strokeOpacity="0.7" strokeWidth="2" />)}
              </g>
            ))}
          </g>
          {/* tick ring, counter-rotating */}
          <g className="scene-spin-rev">
            {ticks.map((_, i) => (
              <line key={i} transform={`rotate(${i * 5})`} x1="0" x2="0" y1="-206" y2={i % 6 ? -196 : -186} stroke={glow} strokeOpacity="0.8" strokeWidth={i % 6 ? 1.5 : 3} />
            ))}
            <circle r="214" fill="none" stroke={glow} strokeOpacity="0.4" strokeWidth="1.5" strokeDasharray="4 10" />
          </g>
          {/* inner chamber + triangular core */}
          <circle r="160" fill={dark ? '#06121D' : '#F4FBFE'} stroke={glow} strokeWidth="3" />
          <circle r="138" fill="none" stroke={glow} strokeOpacity="0.5" strokeWidth="10" strokeDasharray="2 6" className="scene-spin-slow" />
          <g className={busy ? 'scene-core-fast' : 'scene-core'}>
            <circle r="95" fill={glow} opacity={dark ? 0.35 : 0.12} />
            <polygon points="0,-92 80,46 -80,46" fill="none" stroke={core} strokeWidth="10" strokeLinejoin="round" />
            <polygon points="0,-58 50,29 -50,29" fill={glow} opacity={dark ? 0.85 : 0.35} />
            <circle r="26" fill={core} />
          </g>
          {/* HUD arcs */}
          <g className="scene-spin-hud" fill="none" stroke={glow} strokeLinecap="round">
            {/* invisible full circle keeps the group's box centred so it spins around the core */}
            <circle r="400" stroke="none" />
            <path d="M -360 0 A 360 360 0 0 1 -255 -255" strokeWidth="3" strokeOpacity="0.6" />
            <path d="M 255 255 A 360 360 0 0 1 0 360" strokeWidth="3" strokeOpacity="0.6" />
            <path d="M 0 -400 A 400 400 0 0 1 283 -283" strokeWidth="1.5" strokeOpacity="0.35" strokeDasharray="12 8" />
          </g>
          <g fontFamily="Orbitron, sans-serif" fontSize="15" fill={glow} fillOpacity="0.75" letterSpacing="2">
            <text x="-470" y="-300">CORE OUTPUT 3.2 GJ/s</text>
            <text x="-470" y="-276">PALLADIUM 94.6%</text>
            <text x="230" y="390">SYS NOMINAL</text>
          </g>
        </g>
      </Full>
      {dark && <div className="scene-scanlines absolute inset-0" />}
      <div className="scene-sweep absolute inset-x-0 h-24" style={{ background: `linear-gradient(to bottom, transparent, ${glow}${dark ? '14' : '0d'}, transparent)` }} />
    </>
  );
}

// ------------------------------------------------------------------ Truck Art

const TRUCK = ['#D1006F', '#FFB400', '#00A3A3', '#1B3FA0', '#C1121F', '#2E8B57'];

function TileBand({ flip }) {
  return (
    <svg className={`absolute inset-x-0 ${flip ? 'bottom-0' : 'top-0'} h-12 w-full`} aria-hidden="true">
      <defs>
        <pattern id={`chamak-${flip ? 'b' : 't'}`} width="48" height="48" patternUnits="userSpaceOnUse">
          {TRUCK.slice(0, 4).map((c, i) => (
            <polygon key={i} points={['24,0 48,24 24,24', '48,24 24,48 24,24', '24,48 0,24 24,24', '0,24 24,0 24,24'][i]} fill={c} />
          ))}
          <circle cx="24" cy="24" r="5" fill="#FFF7E8" />
          <circle cx="24" cy="24" r="2.4" fill="#C1121F" />
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill={`url(#chamak-${flip ? 'b' : 't'})`} />
    </svg>
  );
}

function Medallion({ className }) {
  return (
    <svg className={`absolute h-40 w-40 ${className}`} viewBox="-60 -60 120 120" aria-hidden="true">
      {Array.from({ length: 12 }).map((_, i) => (
        <ellipse key={i} transform={`rotate(${i * 30})`} cx="0" cy="-34" rx="9" ry="22" fill={TRUCK[i % 6]} opacity="0.9" />
      ))}
      <circle r="20" fill="#FFB400" />
      <circle r="12" fill="#1B3FA0" />
      <circle r="5" fill="#FFF7E8" />
    </svg>
  );
}

function TruckArt({ dark }) {
  return (
    <>
      <Full>
        <defs>
          <radialGradient id="truck-sun" cx="50%" cy="45%" r="60%">
            <stop offset="0%" stopColor="#FFB400" stopOpacity={dark ? 0.16 : 0.22} />
            <stop offset="100%" stopColor="#FFB400" stopOpacity="0" />
          </radialGradient>
        </defs>
        <rect width="1600" height="1000" fill="url(#truck-sun)" />
        {Array.from({ length: 24 }).map((_, i) => (
          <path key={i} d="M800 450 L780 -200 L820 -200 Z" fill={TRUCK[i % 6]} opacity={dark ? 0.05 : 0.07} transform={`rotate(${i * 15} 800 450)`} />
        ))}
      </Full>
      <TileBand />
      {/* hanging chain + bells */}
      <svg className="absolute inset-x-0 top-12 h-16 w-full" aria-hidden="true">
        {Array.from({ length: 40 }).map((_, i) => (
          <g key={i} className="scene-bell" style={{ transformOrigin: `${i * 60 + 30}px 0px`, animationDelay: `${(i % 7) * -0.4}s` }}>
            <line x1={i * 60 + 30} y1="0" x2={i * 60 + 30} y2="26" stroke="#B0B7BE" strokeWidth="2" strokeDasharray="3 2" />
            <path d={`M${i * 60 + 22} 34 q8 -14 16 0 z`} fill={TRUCK[(i + 1) % 6]} />
            <circle cx={i * 60 + 30} cy="36" r="2.6" fill="#FFB400" />
          </g>
        ))}
      </svg>
      <Medallion className="-left-16 -top-6 opacity-80" />
      <Medallion className="-bottom-14 -right-14 opacity-80" />
      <TileBand flip />
    </>
  );
}

// ------------------------------------------------------------------ Chai Dhaba

function ChaiDhaba({ dark }) {
  const bulbs = Array.from({ length: 16 });
  return (
    <>
      <Full>
        <defs>
          <linearGradient id="counter" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor={dark ? '#5A3A24' : '#A87A52'} />
            <stop offset="100%" stopColor={dark ? '#2E1D12' : '#7A5233'} />
          </linearGradient>
        </defs>
        {/* string lights */}
        <path d="M-20 18 Q 400 78 800 28 T 1620 38" fill="none" stroke={dark ? '#3A2B21' : '#6B5241'} strokeWidth="2.5" />
        {bulbs.map((_, i) => {
          const x = -20 + i * 108, y = 14 + 26 * Math.sin((i / 15) * Math.PI * 2.1);
          const c = ['#FFD166', '#FF8C42', '#7CC6A4', '#F25C54'][i % 4];
          return (
            <g key={i} className="scene-twinkle" style={{ animationDelay: `${(i * 0.37) % 2.2}s` }}>
              <circle cx={x} cy={y + 14} r="26" fill={c} opacity={dark ? 0.22 : 0.08} />
              <rect x={x - 3} y={y} width="6" height="6" fill={dark ? '#3A2B21' : '#6B5241'} />
              <ellipse cx={x} cy={y + 14} rx="7" ry="9" fill={c} />
            </g>
          );
        })}
        {/* the big patila */}
        <g transform="translate(1390 760)" opacity={dark ? 0.85 : 0.75}>
          <ellipse cx="0" cy="150" rx="150" ry="22" fill="#000" opacity="0.15" />
          <path d="M-120 -10 h240 l-14 150 q-106 26 -212 0 z" fill={dark ? '#8C97A1' : '#B9C2CA'} stroke={dark ? '#5D6770' : '#7E8891'} strokeWidth="4" />
          <ellipse cx="0" cy="-10" rx="120" ry="22" fill={dark ? '#5A3A24' : '#8B5A2B'} stroke={dark ? '#5D6770' : '#7E8891'} strokeWidth="4" />
          <ellipse cx="0" cy="-12" rx="104" ry="16" fill="#B5651D" />
          <path d="M-150 20 q-30 0 -30 30" stroke={dark ? '#5D6770' : '#7E8891'} strokeWidth="8" fill="none" />
          {[0, 1, 2].map(i => (
            <path key={i} className="scene-steam" style={{ animationDelay: `${i * 1.1}s` }}
              d={`M${-50 + i * 50} -40 q-18 -40 0 -80 q18 -40 0 -80`} fill="none" stroke={dark ? '#F3E6D6' : '#FFFFFF'} strokeOpacity="0.45" strokeWidth="10" strokeLinecap="round" />
          ))}
        </g>
      </Full>
      <svg className="absolute inset-x-0 bottom-0 h-7 w-full" aria-hidden="true">
        <rect width="100%" height="100%" fill="url(#counter)" />
        <rect width="100%" height="3" fill={dark ? '#7A5233' : '#C49A6C'} />
      </svg>
    </>
  );
}

// ------------------------------------------------------------------ Margalla Night

function Margalla({ dark }) {
  const stars = Array.from({ length: 90 }, (_, i) => ({ x: (i * 397) % 1600, y: (i * 211) % 520, r: 0.6 + ((i * 7) % 10) / 9 }));
  const lights = Array.from({ length: 70 }, (_, i) => ({ x: (i * 233) % 1600, y: 905 + ((i * 37) % 60) }));
  return (
    <Full>
      <defs>
        <linearGradient id="sky" x1="0" x2="0" y1="0" y2="1">
          {dark ? <><stop offset="0%" stopColor="#050B10" /><stop offset="70%" stopColor="#0B1A16" /><stop offset="100%" stopColor="#1C2B22" /></>
            : <><stop offset="0%" stopColor="#F6E3D2" /><stop offset="55%" stopColor="#E8EFEA" /><stop offset="100%" stopColor="#CFDDD4" /></>}
        </linearGradient>
      </defs>
      <rect width="1600" height="1000" fill="url(#sky)" opacity={dark ? 0.95 : 0.7} />
      {dark ? (
        <>
          {stars.map((s, i) => <circle key={i} className="scene-twinkle" style={{ animationDelay: `${(i * 0.13) % 3}s` }} cx={s.x} cy={s.y} r={s.r} fill="#EAF2FF" />)}
          <path d="M1290 150 a62 62 0 1 0 50 104 a50 50 0 1 1 -50 -104z" fill="#F4E9C8" opacity="0.9" />
        </>
      ) : (
        <>
          <circle cx="1240" cy="330" r="70" fill="#F6C177" opacity="0.55" />
          {[0, 1, 2].map(i => <path key={i} className="scene-bird" style={{ animationDelay: `${i * 1.7}s` }} d={`M${300 + i * 80} ${200 + i * 30} q10 -10 20 0 q10 -10 20 0`} stroke="#3E5A50" strokeWidth="2.5" fill="none" />)}
        </>
      )}
      <path d="M0 760 L120 690 L240 720 L380 610 L520 680 L660 600 L800 660 L940 590 L1080 650 L1220 580 L1360 640 L1480 600 L1600 650 L1600 1000 L0 1000Z" fill={dark ? '#0F231C' : '#AFC4B8'} opacity={dark ? 1 : 0.7} />
      <path d="M0 830 L160 760 L300 800 L460 720 L620 790 L760 740 L920 800 L1060 730 L1220 790 L1380 740 L1600 800 L1600 1000 L0 1000Z" fill={dark ? '#0A1914' : '#8FAA9C'} opacity={dark ? 1 : 0.75} />
      {/* a small mosque silhouette on the plain */}
      <g transform="translate(340 868)" fill={dark ? '#06100D' : '#6F8C7F'}>
        <path d="M-40 30 L0 -6 L40 30 Z" />
        {[-52, -34, 34, 52].map(x => <rect key={x} x={x - 2} y="-34" width="4" height="64" />)}
      </g>
      <path d="M0 900 L1600 880 L1600 1000 L0 1000Z" fill={dark ? '#07120F' : '#7A9688'} />
      {dark && lights.map((l, i) => <circle key={i} className="scene-twinkle" style={{ animationDelay: `${(i * 0.29) % 2.5}s` }} cx={l.x} cy={l.y} r="1.8" fill={i % 3 ? '#E8B04B' : '#FFF1C4'} />)}
      {!dark && <rect className="scene-mist" x="-200" y="760" width="2000" height="90" fill="#FFFFFF" opacity="0.35" />}
    </Full>
  );
}

// ------------------------------------------------------------------ Lahore Monsoon

function Monsoon({ dark }) {
  const drops = Array.from({ length: 26 }, (_, i) => ({ x: (i * 173) % 1600, y: (i * 389) % 1000, r: 4 + (i % 5) * 2 }));
  return (
    <>
      <Full>
        <defs>
          <linearGradient id="storm" x1="0" x2="0" y1="0" y2="1">
            {dark ? <><stop offset="0%" stopColor="#1A2430" /><stop offset="100%" stopColor="#0E151D" /></>
              : <><stop offset="0%" stopColor="#C9D5E1" /><stop offset="100%" stopColor="#E7EDF3" /></>}
          </linearGradient>
        </defs>
        <rect width="1600" height="1000" fill="url(#storm)" opacity="0.85" />
        <g className="scene-clouds" fill={dark ? '#26323F' : '#B4C3D2'} opacity="0.9">
          {[0, 1, 2, 3, 4].map(i => <ellipse key={i} cx={i * 380 + 100} cy={40 + (i % 2) * 30} rx="260" ry="90" />)}
        </g>
        {drops.map((d, i) => (
          <g key={i} opacity={dark ? 0.35 : 0.5}>
            <circle cx={d.x} cy={d.y} r={d.r} fill="none" stroke={dark ? '#7AA7D9' : '#FFFFFF'} strokeWidth="1.2" />
            <circle cx={d.x - d.r * 0.35} cy={d.y - d.r * 0.35} r={d.r * 0.25} fill="#FFFFFF" opacity="0.7" />
          </g>
        ))}
        {!dark && [0, 1, 2].map(i => <ellipse key={i} className="scene-ripple" style={{ animationDelay: `${i * 1.3}s` }} cx={300 + i * 520} cy="960" rx="40" ry="8" fill="none" stroke="#2F62A0" strokeOpacity="0.4" />)}
      </Full>
      <div className={`scene-rain absolute inset-0 ${dark ? 'opacity-70' : 'opacity-40'}`} />
      <div className="scene-rain scene-rain-far absolute inset-0 opacity-30" />
      {dark && <div className="scene-lightning absolute inset-0" />}
    </>
  );
}

// ------------------------------------------------------------------ Lapis & Gold

function Lapis({ dark }) {
  const gold = dark ? '#D4AF37' : '#B8892B';
  const lapis = dark ? '#7C9BF0' : '#1F3A93';
  return (
    <Full align="xMidYMin slice">
      <defs>
        <pattern id="jali" width="36" height="36" patternUnits="userSpaceOnUse">
          <path d="M18 0 L36 18 L18 36 L0 18 Z M18 9 L27 18 L18 27 L9 18 Z" fill="none" stroke={gold} strokeOpacity="0.45" strokeWidth="1.5" />
        </pattern>
        <pattern id="girih" width="60" height="60" patternUnits="userSpaceOnUse">
          <path d="M30 4 L37 23 L56 30 L37 37 L30 56 L23 37 L4 30 L23 23 Z" fill={lapis} fillOpacity="0.5" stroke={gold} strokeWidth="1.5" />
        </pattern>
      </defs>
      {/* jharokha: pointed arch framing the conversation */}
      <path d="M260 1000 V340 Q260 140 560 90 Q800 40 800 -10 Q800 40 1040 90 Q1340 140 1340 340 V1000"
        fill="none" stroke={gold} strokeWidth="5" opacity="0.8" />
      <path d="M290 1000 V350 Q290 170 575 120 Q800 75 800 30 Q800 75 1025 120 Q1310 170 1310 350 V1000"
        fill="none" stroke={gold} strokeWidth="1.5" opacity="0.6" />
      {/* jali screens on both sides */}
      <rect x="40" y="200" width="180" height="800" fill="url(#jali)" />
      <rect x="1380" y="200" width="180" height="800" fill="url(#jali)" />
      <rect x="40" y="200" width="180" height="800" fill="none" stroke={gold} strokeWidth="3" />
      <rect x="1380" y="200" width="180" height="800" fill="none" stroke={gold} strokeWidth="3" />
      {/* girih band along the top */}
      <rect x="0" y="0" width="1600" height="60" fill="url(#girih)" opacity="0.9" />
      <line x1="0" y1="62" x2="1600" y2="62" stroke={gold} strokeWidth="2" />
      {/* lotus finial */}
      <g transform="translate(800 30)" fill={gold}>
        <path d="M0 -26 q12 14 0 34 q-12 -20 0 -34z" />
        <path d="M-6 6 q-18 -4 -24 -18 q16 0 24 18z" />
        <path d="M6 6 q18 -4 24 -18 q-16 0 -24 18z" />
      </g>
    </Full>
  );
}

const SCENES = { jarvis: ArcReactor, truck: TruckArt, chai: ChaiDhaba, margalla: Margalla, monsoon: Monsoon, lapis: Lapis };

// How much of the hand-drawn illustration shows over the living light (full-sky ones are dimmed so the aurora reads)
const ART_OPACITY = { jarvis: 0.85, truck: 0.9, chai: 0.9, margalla: 0.5, monsoon: 0.5, lapis: 0.9 };

export default function ThemeScene({ themeId, dark, busy, tier }) {
  const Scene = SCENES[themeId];
  if (!Scene) return null;
  return (
    <div className="pointer-events-none absolute inset-0 -z-10 overflow-hidden" data-scene={themeId}>
      <LiveBackground themeId={themeId} dark={dark} busy={busy} tier={tier} />
      <div className="absolute inset-0 scene-art" style={{ opacity: ART_OPACITY[themeId] ?? 0.8 }}>
        <Scene dark={dark} busy={busy} />
      </div>
    </div>
  );
}