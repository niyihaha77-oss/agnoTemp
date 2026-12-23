import { ExportOutlined, ReloadOutlined } from '@ant-design/icons'
import { Button } from 'antd'
import type { ConnectionState } from '../hooks/useHealth'

const profiles = { dev: '开发环境', test: '测试环境', prod: '生产环境' }
const providers = { local: '本地模型', azure: 'Azure', openai: 'OpenAI 兼容' }

export function Connection({ connection, retry, running = false }: {
  connection: ConnectionState
  retry: () => void
  running?: boolean
}) {
  return (
    <header className="topbar">
      <div className="frame nav">
        <div className="brand">
          <svg width="35" height="35" viewBox="0 0 36 36" aria-hidden="true">
            <rect width="36" height="36" rx="10" fill="#115f55" />
            <path d="M7 25 16.8 8h4.5l-9.8 17H7Z" fill="#f3fffd" />
            <path d="M17 25h12l-6.2-10.6-2.4 4.1 1.6 2.8h-2.8Z" fill="#a5efcf" />
          </svg>
          <strong>中航 Agent</strong>
          <span className="nav-label">调试工作台</span>
        </div>
        <div className="connection">
          {connection.state === 'checking' && <span>连接中…</span>}
          {connection.state === 'offline' &&
            <Button icon={<ReloadOutlined />} onClick={retry}>重新连接</Button>}
          {(connection.state === 'ready' || connection.state === 'locked') && (
            <>
              <span className="environment">
                <i className="dot" />
                {profiles[connection.health.profile]} · {providers[connection.health.provider]}
              </span>
              {connection.state === 'ready' &&
                <Button aria-label="刷新入口" title={running ? '运行结束后可刷新入口' : '刷新入口'} type="text" disabled={running}
                  icon={<ReloadOutlined />} onClick={retry} />}
              {connection.health.profile !== 'prod' && !connection.health.auth_required &&
                <a className="docs-link" href="/docs" target="_blank" rel="noreferrer">
                  API 文档 <ExportOutlined />
                </a>}
            </>
          )}
        </div>
      </div>
    </header>
  )
}
