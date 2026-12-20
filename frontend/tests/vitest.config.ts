import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'
import { contractDefines } from '../vite.config'

export default defineConfig({
  define: contractDefines,
  plugins: [react()],
  test: {
    include: ['tests/**/*.test.{ts,tsx}'],
    environment: 'node',
    restoreMocks: true,
    unstubGlobals: true,
  },
})
