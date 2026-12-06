import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { fileURLToPath } from 'node:url'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://100.90.164.67:8000',
      '/profile': 'http://100.90.164.67:8000',
      '/rooms': 'http://100.90.164.67:8000',
      '/dev': 'http://100.90.164.67:8000',
      '/ws': {
        target: 'ws://100.90.164.67:8000',
        ws: true,
      },
    },
  },
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
})
