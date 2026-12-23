import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'
import viteConfig, { contractDefines } from '../vite.config'

// 仅在 Node 中加载 Vite。浏览器测试环境只需要路由匹配规则。
const config = viteConfig({ command: 'serve', mode: 'development' })

export default defineConfig({
  define: {
    ...contractDefines,
    __PROXY_RULES__: {
      server: Object.keys(config.server?.proxy ?? {}),
      preview: Object.keys(config.preview?.proxy ?? {}),
    },
  },
  plugins: [react()],
  test: {
    include: ['tests/**/*.test.{ts,tsx}'],
    environment: 'node',
    restoreMocks: true,
    unstubGlobals: true,
  },
})
