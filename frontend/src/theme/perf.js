import { useEffect, useState } from 'react';

// Visual-effects tiers. Chotuu looks at the device (graphics chip, CPU cores, memory, phone vs PC, battery saver) and
// picks how much animation to run, so it stays smooth everywhere. If a device still struggles, it steps down by itself
// and remembers. Pick a level by hand in the theme panel (Visual effects) if you prefer.
//   high    full shader at good resolution, 60+ glowing particles, glass blur everywhere
//   medium  lighter shader, fewer particles
//   low     tiny shader, no particles, no glass blur (flat panels), calmer animation
//   minimal no shader at all: a still gradient, no blur, almost no animation (software-only graphics, very old devices)

export const TIERS = ['minimal', 'low', 'medium', 'high'];
export const TIER_PARAMS = {
  high: { shader: true, scale: 0.5, fps: 45, particles: 64 },
  medium: { shader: true, scale: 0.34, fps: 30, particles: 28 },
  low: { shader: true, scale: 0.2, fps: 20, particles: 0 },
  minimal: { shader: false, scale: 0.2, fps: 1, particles: 0 },
};
const MODE_KEY = 'chotuu.fx'; // auto | high | medium | low | off
const AUTO_KEY = 'chotuu.fx.auto'; // the lowest tier this device proved it needs (set automatically)

const SOFTWARE = /swiftshader|llvmpipe|software|basic render|microsoft basic|softpipe/i;
const WEAK = /intel.*(hd|uhd|iris)|mali-[t]?[2-5]\d?\d?|adreno.*\b[1-5]\d\d\b|powervr|videocore/i;

function gpuRenderer() {
  try {
    const c = document.createElement('canvas');
    const gl = c.getContext('webgl') || c.getContext('experimental-webgl');
    if (!gl) return null;
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    const name = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
    gl.getExtension('WEBGL_lose_context')?.loseContext();
    return String(name || '');
  } catch {
    return null;
  }
}

export function detectTier() {
  const nav = navigator;
  const gpu = gpuRenderer();
  if (gpu === null || SOFTWARE.test(gpu)) return 'minimal'; // no WebGL, or it runs on the CPU
  if (nav.connection && nav.connection.saveData) return 'low';
  const cores = nav.hardwareConcurrency || 4;
  const mem = nav.deviceMemory || 4;
  const phone = window.matchMedia('(pointer: coarse)').matches;
  let tier = cores >= 8 && mem >= 8 && !phone ? 'high' : cores >= 4 && mem >= 4 ? 'medium' : 'low';
  if (phone && tier === 'high') tier = 'medium';
  if (WEAK.test(gpu)) tier = TIERS[Math.max(1, TIERS.indexOf(tier) - 1)]; // integrated / mobile chips: one step down
  return tier;
}

export function fxMode() {
  return localStorage.getItem(MODE_KEY) || 'auto';
}

export function currentTier() {
  const mode = fxMode();
  if (mode === 'off') return 'minimal';
  if (TIERS.includes(mode)) return mode;
  let tier = detectTier();
  const proven = localStorage.getItem(AUTO_KEY);
  if (proven && TIERS.indexOf(proven) < TIERS.indexOf(tier)) tier = proven;
  return tier;
}

export function setFxMode(mode) {
  localStorage.setItem(MODE_KEY, mode);
  if (mode === 'auto') localStorage.removeItem(AUTO_KEY); // re-detect from scratch
  window.dispatchEvent(new Event('chotuu-fx'));
}

// called by the background when it can't hold its frame rate even at the smallest size
export function downgrade() {
  if (fxMode() !== 'auto') return;
  const i = TIERS.indexOf(currentTier());
  if (i > 0) {
    localStorage.setItem(AUTO_KEY, TIERS[i - 1]);
    window.dispatchEvent(new Event('chotuu-fx'));
  }
}

export function useFx() {
  const [state, setState] = useState(() => ({ tier: currentTier(), mode: fxMode() }));
  useEffect(() => {
    const update = () => setState({ tier: currentTier(), mode: fxMode() });
    window.addEventListener('chotuu-fx', update);
    return () => window.removeEventListener('chotuu-fx', update);
  }, []);
  useEffect(() => { document.documentElement.dataset.fx = state.tier; }, [state.tier]);
  return state;
}
