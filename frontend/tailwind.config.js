/* The colours of the project: blue-shift and pulsar on black, the rest only for states.
   The pages use the usual Tailwind names, so the names stay and the values change here. */
const pulsar = { 300: '#E6B8FF', 400: '#D88CFF', 500: '#C43CFF', 600: '#8d18c2', 700: '#6f1299' }
const blue = { 300: '#B7CFFF', 400: '#8FB4FF', 500: '#4C82FF', 600: '#2660F0', 700: '#1D4FD0' }
const ion = { 300: '#8DE8FF', 400: '#5EDDFF', 500: '#1FB4DC', 600: '#0E6F8C', 700: '#0B5970' }
const dust = { 300: '#FFD09B', 400: '#FFB35C', 500: '#D9822B', 600: '#9A5510', 700: '#7A430C' }
const red = { 200: '#FFC4B0', 300: '#FFA488', 400: '#FF8A66', 500: '#FF4A1C', 600: '#C2330C', 700: '#9B2809', 950: '#2A0D05' }

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Golos Text', 'system-ui', 'sans-serif'],
        mono: ['Golos Text', 'system-ui', 'sans-serif'], // figures of one width come from tabular-nums
      },
      fontSize: {
        '2xs': ['0.8125rem', '1.125rem'],
        xs: ['0.8125rem', '1.125rem'],
        sm: ['0.9375rem', '1.4rem'],
      },
      colors: {
        zinc: {
          50: '#F4F6FF', 100: '#F4F6FF', 200: '#E3E7F7', 300: '#CBD0E3', 400: '#B3B9CF', 500: '#66708f',
          600: '#3a4159', 700: '#262B3D', 800: '#151a28', 900: '#0C0F18', 950: '#05070D',
        },
        blue, indigo: blue, sky: blue,
        violet: pulsar, purple: pulsar, rose: dust,
        emerald: ion, amber: dust, orange: dust, yellow: dust,
        red,
      },
      // Small grey text on the panels: 5.9 and more
      textColor: { zinc: { 500: '#9AA2BE', 600: '#8D95B3', 700: '#8D95B3' } },
      keyframes: {
        'fade-in': { from: { opacity: 0, transform: 'translateY(6px)' }, to: { opacity: 1, transform: 'translateY(0)' } },
        blink: { '0%,100%': { opacity: 1 }, '50%': { opacity: 0 } },
        bounce3: { '0%,80%,100%': { transform: 'translateY(0)' }, '40%': { transform: 'translateY(-5px)' } },
        changed: { '0%,60%': { backgroundColor: 'rgba(196,60,255,0.28)' }, '100%': { backgroundColor: 'transparent' } },
      },
      animation: {
        'fade-in': 'fade-in 0.22s ease-out',
        blink: 'blink 1s step-end infinite',
        bounce3: 'bounce3 1.2s infinite ease-in-out',
        changed: 'changed 2.6s ease-out',
      },
    },
  },
  plugins: [],
}
