// Six palettes, each with a light and a dark mode.
// Token roles: bg (page) · panel (sidebar) · surface (composer, code, cards) · ink / soft / faint (text)
// line (hairlines) · accent / onaccent (actions) · accent2 (Chotuu's second glow) · user / onuser (your messages)
// code (code block background) · danger · ok

export const THEMES = [
  {
    id: 'chai',
    name: 'Chai Dhaba',
    blurb: 'Strong chai, caramel, mint-green dhaba walls',
    light: {
      bg: '#EAF1EC', panel: '#DDE8E1', surface: '#FFFFFF', ink: '#2B1D14', soft: '#5E4A3C', faint: '#93816F',
      line: '#C9D8CE', accent: '#A8561B', onaccent: '#FFF8F0', accent2: '#2E8B6E', user: '#F1DFC8', onuser: '#2B1D14',
      code: '#2B1D14', danger: '#B3261E', ok: '#2E7D4F',
    },
    dark: {
      bg: '#1A130F', panel: '#140E0B', surface: '#261C16', ink: '#F3E6D6', soft: '#C9B29C', faint: '#8C7563',
      line: '#3A2B21', accent: '#E19A4E', onaccent: '#1A130F', accent2: '#4FB394', user: '#3B2A1E', onuser: '#F3E6D6',
      code: '#110C09', danger: '#F2867C', ok: '#7CCB9A',
    },
  },
  {
    id: 'truck',
    name: 'Truck Art',
    blurb: 'Magenta, marigold and teal, painted with love',
    light: {
      bg: '#FFF7E8', panel: '#FCEBD0', surface: '#FFFFFF', ink: '#1B1035', soft: '#4A3D6B', faint: '#8B80A6',
      line: '#F0D9B5', accent: '#D1006F', onaccent: '#FFFFFF', accent2: '#00A3A3', user: '#1B3FA0', onuser: '#FFF7E8',
      code: '#1B1035', danger: '#C1121F', ok: '#0E8A5F',
    },
    dark: {
      bg: '#140A2A', panel: '#0E0620', surface: '#22143F', ink: '#FFF2D3', soft: '#D9C7F0', faint: '#9886B8',
      line: '#35245E', accent: '#FF3FA4', onaccent: '#140A2A', accent2: '#FFB400', user: '#1F3F9E', onuser: '#FFF2D3',
      code: '#0B0518', danger: '#FF7A85', ok: '#4FE0A9',
    },
  },
  {
    id: 'margalla',
    name: 'Margalla Night',
    blurb: 'Pine hills above the city, lights below',
    light: {
      bg: '#EDF2EF', panel: '#E1EAE5', surface: '#FFFFFF', ink: '#12241E', soft: '#3E5A50', faint: '#7E968C',
      line: '#CFDDD6', accent: '#2F6B57', onaccent: '#F4FAF7', accent2: '#C98A1E', user: '#D7E6DE', onuser: '#12241E',
      code: '#12241E', danger: '#B3261E', ok: '#2F6B57',
    },
    dark: {
      bg: '#0B1613', panel: '#08110E', surface: '#13221D', ink: '#E4EEE9', soft: '#A9C2B8', faint: '#6C877C',
      line: '#1F3530', accent: '#E8B04B', onaccent: '#0B1613', accent2: '#6FB59B', user: '#1C332B', onuser: '#E4EEE9',
      code: '#060D0B', danger: '#F2867C', ok: '#7CCB9A',
    },
  },
  {
    id: 'jarvis',
    name: 'Arc Reactor',
    blurb: 'JARVIS blue on deep navy, hot-rod gold',
    light: {
      bg: '#F0F6FA', panel: '#E3EEF5', surface: '#FFFFFF', ink: '#0A1A26', soft: '#35546A', faint: '#7894A8',
      line: '#CFE0EB', accent: '#0279A0', onaccent: '#FFFFFF', accent2: '#B7791F', user: '#DCEEF7', onuser: '#0A1A26',
      code: '#0A1A26', danger: '#B3261E', ok: '#1F7A55',
    },
    dark: {
      bg: '#050B14', panel: '#03070D', surface: '#0B1624', ink: '#D8F3FF', soft: '#8FB8CC', faint: '#557587',
      line: '#14283C', accent: '#38D6F5', onaccent: '#03111A', accent2: '#F5B638', user: '#0F2A3F', onuser: '#D8F3FF',
      code: '#02060B', danger: '#FF8A80', ok: '#5EE6A8',
    },
  },
  {
    id: 'monsoon',
    name: 'Lahore Monsoon',
    blurb: 'Rain-washed blues and wet-leaf green',
    light: {
      bg: '#E7EDF3', panel: '#DAE3EC', surface: '#F9FBFD', ink: '#1C2834', soft: '#45586B', faint: '#8194A6',
      line: '#C9D5E1', accent: '#2F62A0', onaccent: '#FFFFFF', accent2: '#3F8F55', user: '#D3E1EE', onuser: '#1C2834',
      code: '#1C2834', danger: '#B3261E', ok: '#3F8F55',
    },
    dark: {
      bg: '#0E151D', panel: '#0A1016', surface: '#172230', ink: '#DCE6EF', soft: '#9DB0C2', faint: '#62778B',
      line: '#223244', accent: '#7AA7D9', onaccent: '#0E151D', accent2: '#7CC48B', user: '#1D2E40', onuser: '#DCE6EF',
      code: '#080D13', danger: '#F2867C', ok: '#7CC48B',
    },
  },
  {
    id: 'lapis',
    name: 'Lapis & Gold',
    blurb: 'Mughal miniature lapis with gold leaf',
    light: {
      bg: '#F4F4F1', panel: '#E9E8E1', surface: '#FFFFFF', ink: '#16183A', soft: '#40446E', faint: '#8A8CA8',
      line: '#DAD8CB', accent: '#1F3A93', onaccent: '#FFFFFF', accent2: '#B8892B', user: '#E4E8F6', onuser: '#16183A',
      code: '#16183A', danger: '#B3261E', ok: '#2E7D4F',
    },
    dark: {
      bg: '#0D1130', panel: '#090C24', surface: '#161B44', ink: '#F1E9D2', soft: '#C7C0A6', faint: '#837D69',
      line: '#262C5E', accent: '#D4AF37', onaccent: '#0D1130', accent2: '#7C9BF0', user: '#1E2557', onuser: '#F1E9D2',
      code: '#070A1E', danger: '#FF8A80', ok: '#8BD3A0',
    },
  },
];

export const THEME_BY_ID = Object.fromEntries(THEMES.map(t => [t.id, t]));

// "Auto": the day moves through the palettes
export function themeForHour(hour) {
  if (hour >= 5 && hour < 10) return 'chai';
  if (hour >= 10 && hour < 16) return 'lapis';
  if (hour >= 16 && hour < 19) return 'truck';
  return 'margalla';
}

export function hexToTriplet(hex) {
  const n = parseInt(hex.slice(1), 16);
  return `${(n >> 16) & 255} ${(n >> 8) & 255} ${n & 255}`;
}
