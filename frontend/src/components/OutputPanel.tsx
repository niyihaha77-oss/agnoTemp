import { CheckCircleFilled, ClockCircleOutlined, CopyOutlined } from '@ant-design/icons'
import { Alert, App, Button, Spin, Tabs, Tooltip, Typography } from 'antd'
import type { Mode } from '../api/protocol'
import type { RunState } from '../hooks/useAgentRun'

function EmptyResult() {
  return (
    <div className="empty">
      <svg width="120" height="96" viewBox="0 0 120 96" fill="none" aria-hidden="true">
        <ellipse cx="58" cy="84" rx="40" ry="5" fill="#eaf3f1" />
        <path d="M29 15h40a5 5 0 0 1 5 5v51a5 5 0 0 1-5 5H29a5 5 0 0 1-5-5V20a5 5 0 0 1 5-5Z"
          fill="#deeee9" stroke="#adcfc4" transform="rotate(-12 49 45)" />
        <rect x="36" y="12" width="53" height="68" rx="7" fill="white" stroke="#83b5a7" strokeWidth="1.7" />
        <path d="M48 28h19m-19 10h29M48 48h23M48 58h13" stroke="#93baaf" strokeWidth="3" strokeLinecap="round" />
        <circle cx="84" cy="68" r="15" fill="#187767" />
        <path d="m81 63 8 5-8 5Z" fill="white" stroke="white" strokeWidth="2" strokeLinejoin="round" />
        <path d="M100 18v10m-5-5h10M15 45v6m-3-3h6" stroke="#91b9ae" strokeWidth="2" strokeLinecap="round" />
      </svg>
      <strong>等待运行</strong>
      <p>提交输入后，在这里查看结果</p>
    </div>
  )
}

interface Props {
  run: RunState
  mode: Mode
  tab: string
  onTab: (tab: string) => void
}

export function OutputPanel({ run, mode, tab, onTab }: Props) {
  const { message } = App.useApp()
  const { result } = run
  const running = run.status === 'running'
  async function copyJson() {
    if (!result) return
    try {
      await navigator.clipboard.writeText(result.json)
      void message.success('已复制 JSON')
    } catch {
      onTab('json')
      void message.info('浏览器未授权剪贴板，请手动复制')
    }
  }

  return (
    <section className="panel output-panel" aria-label="运行结果">
      <Tabs
        activeKey={tab}
        onChange={onTab}
        tabBarExtraContent={<Tooltip title="复制 JSON">
          <Button type="text" aria-label="复制 JSON" icon={<CopyOutlined />}
            disabled={!result} onClick={() => void copyJson()} />
        </Tooltip>}
        items={[
          { key: 'preview', label: '结果预览' },
          { key: 'json', label: 'JSON' },
          { key: 'events', label: '事件流', disabled: mode !== 'stream' },
        ]}
      />
      <div className="output-body">
        {run.status === 'idle' ? <EmptyResult /> : (
          <>
            {run.error && <Alert showIcon type="error" title={run.error} />}
            {run.status === 'cancelled' &&
              <Alert showIcon type="info" title="已停止接收响应，可修改输入后重新运行" />}
            {tab === 'events' ? (
              <ol className="event-log" aria-label="运行事件">
                {run.events.map((event, index) => (
                  <li key={index}><code>{event.type}</code>{event.stepName && <span>{event.stepName}</span>}</li>
                ))}
              </ol>
            ) : tab === 'preview' && result ? result.preview : (
              result && <pre>{result.json}</pre>
            )}
            {tab === 'preview' && mode === 'stream' && run.events.some((e) => e.stepName) &&
              <ol className="steps" aria-label="工作流步骤">
                {run.events.filter((e) => e.stepName).map((e, i) => (
                  <li key={i}>{e.stepName} · {e.type === 'STEP_STARTED' ? '开始' : '完成'}</li>
                ))}
              </ol>}
            {running && <div className="processing" role="status"><Spin size="small" /> 正在生成…</div>}
          </>
        )}
      </div>
      <footer className="run-meta" aria-live="polite">
        {run.status === 'success' && <span className="succeeded"><CheckCircleFilled /> 已完成</span>}
        {run.duration !== undefined && <span><ClockCircleOutlined /> {run.duration} ms</span>}
        {run.id ? <Typography.Text className="trace" title={run.id} copyable={{ text: run.id }}>
          ID {run.id.slice(0, 8)}
        </Typography.Text> : <span>运行后显示耗时与请求 ID</span>}
      </footer>
    </section>
  )
}
