import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'

// The .env file is shared with the backend and lives in the root of the repository
const { BACKEND_URL = 'http://localhost:8000' } = loadEnv('', '..', 'BACKEND_URL')

// npm run build -- --mode demo: the site for GitHub Pages, where the server runs in the browser, see src/browser
export default defineConfig(({ mode }) => ({
  base: mode === 'demo' ? '/knome/' : '/',
  build: { target: 'es2022' },
  worker: { format: 'es' },
  plugins: [
    react(),
    mode !== 'demo' && VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['favicon.svg', 'apple-touch-icon.png'],
      manifest: {
        name: 'Knome',
        short_name: 'Knome',
        description: 'Personal assistant for learning, money and health',
        theme_color: '#F2F2F7',
        background_color: '#F2F2F7',
        display: 'standalone',
        orientation: 'portrait',
        scope: '/',
        start_url: '/',
        icons: [
          {
            src: 'pwa-192x192.png',
            sizes: '192x192',
            type: 'image/png',
          },
          {
            src: 'pwa-512x512.png',
            sizes: '512x512',
            type: 'image/png',
          },
          {
            src: 'pwa-512x512.png',
            sizes: '512x512',
            type: 'image/png',
            purpose: 'any maskable',
          },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,ico,png,svg,woff2}'],
        navigateFallback: '/index.html',
        navigateFallbackDenylist: [/^\/api/, /^\/ws/],
        // No runtime cache: answers of the API hold health and money records
      },
    }),
  ],
  server: {
    port: 5173,
    fs: { allow: ['..'] }, // the demo reads backend/
    proxy: {
      '/api': BACKEND_URL,
      '/ws': { target: BACKEND_URL, ws: true },
    },
  },
}))
