import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // While developing, Vite serves the pages and passes every /api address to Python.
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
})
