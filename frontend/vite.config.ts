import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Portas de desenvolvimento; mude com FRONTEND_PORT e BACKEND_PORT.
const frontendPort = Number(process.env.FRONTEND_PORT ?? 5180)
const backendPort = process.env.BACKEND_PORT ?? '8100'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: frontendPort,
    // Falha em vez de pular para outra porta, que não estaria em CSRF_TRUSTED_ORIGINS.
    strictPort: true,
    // Mesma origem para o navegador: cookies de sessão e CSRF sem CORS.
    proxy: {
      // changeOrigin: false preserva o Host, que o Django compara com o Origin.
      '/api': {
        target: process.env.API_URL ?? `http://localhost:${backendPort}`,
        changeOrigin: false,
      },
    },
  },
})
