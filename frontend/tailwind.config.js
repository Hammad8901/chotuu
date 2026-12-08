// Every colour is a live theme token (set by src/theme/useTheme.js), so one class set serves all six themes
const token = (name) => `rgb(var(--c-${name}) / <alpha-value>)`;

module.exports = {
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      colors: {
        bg: token('bg'),
        panel: token('panel'),
        surface: token('surface'),
        ink: token('ink'),
        soft: token('soft'),
        faint: token('faint'),
        line: token('line'),
        accent: token('accent'),
        onaccent: token('onaccent'),
        accent2: token('accent2'),
        user: token('user'),
        onuser: token('onuser'),
        code: token('code'),
        danger: token('danger'),
        ok: token('ok'),
      },
      fontFamily: {
        sans: ['"Recursive Variable"', '"Segoe UI"', 'sans-serif'],
        mono: ['"Recursive Variable"', 'Consolas', 'monospace'],
        nastaliq: ['"Noto Nastaliq Urdu"', 'serif'],
      },
    },
  },
  plugins: [require('@tailwindcss/forms')],
};
