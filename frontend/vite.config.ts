import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // Mesma origem para o navegador: cookies de sessão e CSRF sem CORS.
    proxy: {
      // changeOrigin: false preserva o Host, que o Django compara com o Origin.
      '/api': {
        target: process.env.API_URL ?? 'http://localhost:8000',
        changeOrigin: false,
      },
    },
  },
})
