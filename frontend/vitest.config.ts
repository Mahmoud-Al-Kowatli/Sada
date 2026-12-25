import { defineConfig } from 'vitest/config'
import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
export default defineConfig({
  plugins: [react()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  test: {
    environment: 'jsdom',
    setupFiles: ['src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    maxWorkers: 2,
    minWorkers: 1,
    coverage: {
      provider: 'v8',
      thresholds: {
        statements: 90,
        'src/features/notifications/**': { statements: 95 },
        'src/shared/utilities/money.ts': { branches: 100 },
        'src/shared/utilities/digits.ts': { branches: 100 },
        'src/shared/validation/identity.ts': { branches: 100 },
        'src/shared/validation/forms.ts': { branches: 100 },
        'src/features/transfers/**': { statements: 95 },
        'src/features/authentication/**': { statements: 95 },
        'src/app/AuthProvider.tsx': { statements: 95 },
        'src/shared/api/client.ts': { statements: 95 },
      },
      include: ['src/**/*.{tsx,ts}'],
      exclude: ['src/**/*.d.ts', 'src/test/**', 'src/shared/api/generated.ts', 'src/main.tsx'],
      reporter: ['text', 'json-summary', 'html'],
    },
  },
})
