import { useEffect, useState } from 'react';
import { THEME_BY_ID, hexToTriplet, themeForHour } from './themes';

const KEY = 'chotuu.appearance';

function load() {
  try {
    return { themeId: 'auto', mode: 'system', ...JSON.parse(localStorage.getItem(KEY) || '{}') };
  } catch {
    return { themeId: 'auto', mode: 'system' };
  }
}

function useClock(minutes = 5) {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), minutes * 60 * 1000);
    return () => clearInterval(t);
  }, [minutes]);
  return now;
}

function useSystemDark() {
  const query = '(prefers-color-scheme: dark)';
  const [dark, setDark] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const mq = window.matchMedia(query);
    const onChange = (e) => setDark(e.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);
  return dark;
}

export function useTheme() {
  const [prefs, setPrefs] = useState(load);
  const now = useClock();
  const systemDark = useSystemDark();

  const resolvedId = prefs.themeId === 'auto' ? themeForHour(now.getHours()) : prefs.themeId;
  const theme = THEME_BY_ID[resolvedId] || THEME_BY_ID.lapis;
  const dark = prefs.mode === 'dark' || (prefs.mode === 'system' && systemDark);

  useEffect(() => {
    const root = document.documentElement;
    const palette = dark ? theme.dark : theme.light;
    Object.entries(palette).forEach(([k, v]) => root.style.setProperty(`--c-${k}`, hexToTriplet(v)));
    root.dataset.theme = theme.id;
    root.dataset.mode = dark ? 'dark' : 'light';
    root.style.colorScheme = dark ? 'dark' : 'light';
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', palette.bg);
  }, [theme, dark]);

  const update = (patch) => {
    setPrefs(prev => {
      const next = { ...prev, ...patch };
      localStorage.setItem(KEY, JSON.stringify(next));
      return next;
    });
  };

  return { ...prefs, theme, dark, update };
}
