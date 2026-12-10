import { defineConfig, mergeConfig } from 'vitest/config'
import viteConfig from './vite.config.ts'

// Datas e limites de mês dependem do fuso; fixá-lo torna os testes determinísticos.
process.env.TZ = 'America/Sao_Paulo'

export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      environment: 'jsdom',
      setupFiles: ['./src/test/setup.ts'],
      restoreMocks: true,
    },
  }),
)
