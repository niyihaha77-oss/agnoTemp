import {
  ApiOutlined, AppstoreOutlined, ClearOutlined, CodeOutlined,
  PlayCircleFilled, ReadOutlined, SnippetsOutlined, StopOutlined,
} from '@ant-design/icons'
import { Alert, Button, Input, Segmented } from 'antd'
import { useState } from 'react'
import { MAX_INPUT, type Mode } from '../api/protocol'
import { Connection } from '../components/Connection'
import { OutputPanel } from '../components/OutputPanel'
import { RequestExample } from '../components/RequestExample'
import { agents } from '../features/agents'
import type { AgentFeature } from '../features/defineAgent'
import { useAgentRun } from '../hooks/useAgentRun'
import { useHealth } from '../hooks/useHealth'

const modes: { value: Mode; label: string }[] = [
  { value: 'stream', label: 'AG-UI 流式' },
  { value: 'json', label: 'HTTP JSON' },
]

export function Workbench() {
  const { connection, retry } = useHealth()
  const first = agents[0]
  return (
    <>
      <Connection connection={connection} retry={retry} />
      <main className="frame workspace">
        {connection.state === 'offline' &&
          <Alert showIcon type="error" title="无法连接 Agent 服务，请检查后端端口和 Vite 代理后重新连接。" />}
        {first
          ? <Runner first={first} connection={connection} />
          : <EmptyWorkbench />}
      </main>
    </>
  )
}

function EmptyWorkbench() {
  return (
    <section className="setup" aria-labelledby="setup-title">
      <div className="setup-icon"><ApiOutlined /></div>
      <h1 id="setup-title">尚未接入 Agent</h1>
      <p>完成后端注册并添加对应的前端页面，即可在这里调试。</p>
      <ol>
        <li>
          <CodeOutlined />
          <div><strong>注册后端 Agent</strong><code>backend/app/agents/<wbr />registry.py</code></div>
        </li>
        <li>
          <AppstoreOutlined />
          <div><strong>添加同名的前端入口</strong><code>frontend/src/features/<wbr />&lt;id&gt;/index.tsx</code></div>
        </li>
      </ol>
      <p className="setup-guide"><ReadOutlined /> 接入步骤见 <code>documents/Agent开发操作手册.md</code></p>
    </section>
  )
}

interface RunnerProps {
  first: AgentFeature
  connection: ReturnType<typeof useHealth>['connection']
}

function Runner({ first, connection }: RunnerProps) {
  const { run, start, cancel, reset } = useAgentRun()
  const [agent, setAgent] = useState(first)
  const [drafts, setDrafts] = useState(() => new Map<string, string>())
  const [mode, setMode] = useState<Mode>('stream')
  const [token, setToken] = useState('')
  const [tab, setTab] = useState('preview')
  const text = drafts.get(agent.id) ?? agent.example
  const running = run.status === 'running'
  const auth = connection.state === 'ready' && connection.health.auth_required
  // 对齐 TextRequest 的 Unicode 空白规则，保留编辑器中的原始草稿。
  const content = text.replace(/^\p{White_Space}+|\p{White_Space}+$/gu, '')
  const length = Array.from(content).length
  const canRun = connection.state === 'ready' && (!auth || !!token.trim())
    && length > 0 && length <= MAX_INPUT && !running

  function clearOutput() {
    reset()
    setTab('preview')
  }

  function edit(value: string) {
    setDrafts((prev) => new Map(prev).set(agent.id, value))
    if (run.status !== 'idle') clearOutput()
  }

  function submit() {
    if (!canRun) return
    void start(agent, mode, content, auth ? token.trim() : '')
  }

  return (
    <>
      <div className="intro">
        <div>
          <h1>{agent.name}助手</h1>
          <p>{agent.description}</p>
        </div>
        <Segmented<string>
          aria-label="选择 Agent" className="agent-switch" size="large"
          value={agent.id} disabled={running}
          options={agents.map(({ id, name, icon }) => ({ label: name, value: id, icon }))}
          onChange={(id) => {
            const selected = agents.find((item) => item.id === id)
            if (selected) {
              clearOutput()
              setAgent(selected)
            }
          }}
        />
      </div>
      {auth && (
        <div className="auth-row">
          <label htmlFor="access-key">服务令牌</label>
          <Input.Password id="access-key" autoComplete="off" disabled={running}
            placeholder="输入 AGENT_API_KEY，无需 Bearer 前缀" value={token}
            onChange={(event) => setToken(event.target.value)} />
          <small>仅在本页内存中使用，刷新即清除</small>
        </div>
      )}
      <div className="panels">
        <section className="panel input-panel" aria-label="输入与运行">
          <div className="input-header">
            <label htmlFor="source">{agent.inputLabel}</label>
            <div>
              <Button type="text" icon={<SnippetsOutlined />} disabled={running}
                onClick={() => edit(agent.example)}>填入示例</Button>
              <Button type="text" icon={<ClearOutlined />} disabled={running || !text}
                onClick={() => edit('')}>清空</Button>
            </div>
          </div>
          <div className="editor">
            <Input.TextArea id="source" placeholder={agent.placeholder}
              value={text} readOnly={running} aria-describedby="counter"
              count={{ max: MAX_INPUT, strategy: () => length }}
              onChange={(event) => edit(event.target.value)}
              onKeyDown={(event) => {
                if ((event.ctrlKey || event.metaKey) && event.key === 'Enter' && !event.nativeEvent.isComposing) {
                  event.preventDefault()
                  submit()
                }
              }}
            />
            <span id="counter" className={length > MAX_INPUT ? 'over' : ''}>
              {length} / {MAX_INPUT}
            </span>
          </div>
          <div className="mode-row">
            <span>调用方式</span>
            <Segmented<Mode> aria-label="调用方式" value={mode} options={modes} disabled={running}
              onChange={(value) => { setMode(value); clearOutput() }} />
          </div>
          <div className="endpoint">
            <code><b>POST</b> {agent.endpoints[mode]}</code>
            <RequestExample agent={agent} mode={mode} auth={auth} />
          </div>
          <footer className="submit-row">
            <span className="shortcut"><kbd>Ctrl</kbd> + <kbd>Enter</kbd> 运行</span>
            {running ?
              <Button danger icon={<StopOutlined />} size="large" onClick={cancel}>停止运行</Button>
              : <Button type="primary" icon={<PlayCircleFilled />} size="large" disabled={!canRun}
                  onClick={submit}>运行 Agent</Button>}
          </footer>
        </section>
        <OutputPanel run={run} mode={mode} tab={tab} onTab={setTab} />
      </div>
    </>
  )
}
