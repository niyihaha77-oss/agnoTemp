import react from '@vitejs/plugin-react'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'

export default defineConfig(({ mode }) => {
  const { API_PROXY_TARGET } = loadEnv(mode, process.cwd(), 'API_')
  const target = API_PROXY_TARGET || 'http://127.0.0.1:7777'
  const proxy = Object.fromEntries(
    ['/api', '/agui', '/agents', '/health', '/docs', '/openapi.json'].map((path) => [
      path, { target, changeOrigin: true },
    ]),
  )

  return {
    base: '/home/',
    plugins: [react()],
    server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy },
    preview: { host: '127.0.0.1', port: 4173, strictPort: true, proxy },
    build: {
      // 已发布的页面与静态资源 URL 保持兼容。Nginx 对入口文件启用重新校验。
      cssCodeSplit: false,
      rollupOptions: {
        output: {
          entryFileNames: 'index.js',
          manualChunks(id) {
            if (/\/node_modules\/(react|react-dom|scheduler)\//.test(id)) return 'react'
            if (id.includes('/node_modules/zod/')) return 'contracts'
            if (/\/node_modules\/(antd|@rc-component|@ant-design)\//.test(id)) return 'antd'
          },
          assetFileNames: (asset) =>
            asset.names.some((name) => name.endsWith('.css'))
              ? 'index.css'
              : 'assets/[name]-[hash][extname]',
        },
      },
    },
    test: { environment: 'node', restoreMocks: true, unstubGlobals: true },
  }
})
