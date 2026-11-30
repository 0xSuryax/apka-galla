import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // our Lottie files use no expressions: the light SVG player is ~60% smaller
  resolve: { alias: { 'lottie-web': 'lottie-web/build/player/lottie_light' } },
  server: {
    host: true,
    proxy: { '/api': 'http://127.0.0.1:8000', '/samples': 'http://127.0.0.1:8000', '/ws': { target: 'ws://127.0.0.1:8000', ws: true } },
  },
})
