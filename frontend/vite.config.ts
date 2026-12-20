import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'
import agentIdRules from '../backend/app/resources/agent_id.json'
import rules from '../backend/app/resources/triage.json'

export type AgentIdRules = typeof agentIdRules
// 只向调试台提供分类名和处理组，关键词与排查建议留在后端。
export type TriageCategory = keyof typeof rules
export const contractDefines = {
  __AGENT_ID_RULES__: agentIdRules,
  __TRIAGE_TEAMS__: Object.fromEntries(
    Object.entries(rules).map(([category, rule]) => [category, rule.team]),
  ),
}

// 新业务优先放在 /api 下。需要其他路径时，在这里登记最小的同源前缀，不带尾斜杠。
const agentProxyPrefixes = ['/api', '/agui']
const proxyPrefixes = [...agentProxyPrefixes, '/agents', '/health', '/docs', '/openapi.json']

export default defineConfig(({ mode }) => {
  const { API_PROXY_TARGET } = loadEnv(mode, process.cwd(), 'API_')
  const target = API_PROXY_TARGET || 'http://127.0.0.1:7777'
  const proxy = Object.fromEntries(
    proxyPrefixes.map((prefix) => {
      // Vite 对普通字符串按开头匹配。限制路径段边界，避免 /api 也代理 /apiary。
      const literal = prefix.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
      return [`^${literal}(?:[/?]|$)`, { target, changeOrigin: true }]
    }),
  )

  return {
    base: '/home/',
    define: contractDefines,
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
  }
})
