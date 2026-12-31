/* Every colour is a variable from src/index.css: there each topic and both themes have their values */
/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    colors: {
      transparent: 'transparent', current: 'currentColor', white: '#fff',
      page: 'var(--page)', card: 'var(--card)', fill: 'var(--fill)', press: 'var(--press)', line: 'var(--line)',
      ink: 'var(--ink)', dim: 'var(--dim)', bad: 'var(--bad)',
      topic: { DEFAULT: 'var(--topic)', solid: 'var(--solid)', icon: 'var(--icon)', mark: 'var(--mark)', soft: 'var(--soft)' },
    },
    fontFamily: { sans: ['Inter', 'system-ui', 'sans-serif'] },
    fontSize: {
      xs: ['0.8125rem', '1.125rem'],
      sm: ['0.9375rem', '1.375rem'],
      base: ['1rem', '1.5rem'],
      lg: ['1.0625rem', '1.5rem'],
      xl: ['1.375rem', { lineHeight: '1.75rem', letterSpacing: '-0.015em' }],
      '2xl': ['1.75rem', { lineHeight: '2rem', letterSpacing: '-0.02em' }],
      '3xl': ['2.125rem', { lineHeight: '2.5rem', letterSpacing: '-0.025em' }],
      '4xl': ['2.75rem', { lineHeight: '3rem', letterSpacing: '-0.03em' }],
    },
    extend: { borderRadius: { card: '1.125rem' } },
  },
  plugins: [],
}
