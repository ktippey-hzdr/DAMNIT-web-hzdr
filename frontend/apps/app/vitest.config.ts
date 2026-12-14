import { defineConfig } from 'vitest/config'

export default defineConfig({
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test-setup.ts'],
    include: ['src/**/*.test.ts', 'src/**/*.test.tsx'],
    // Room for asyncUtilTimeout (5 s, test-setup.ts) on a slow CI runner.
    testTimeout: 20000,
  },
})
