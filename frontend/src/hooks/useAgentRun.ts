import { useEffect, useRef, useState } from 'react'
import { runAgent } from '../api/client'
import type { Mode, StreamEvent } from '../api/protocol'
import type { AgentFeature, RunResult } from '../features/defineAgent'

type Status = 'idle' | 'running' | 'success' | 'cancelled' | 'error'
export interface RunState {
  status: Status
  id?: string
  duration?: number
  result?: RunResult
  error?: string
  events: StreamEvent[]
  partial: string
}

const initial: RunState = { status: 'idle', events: [], partial: '' }

function explain(error: unknown) {
  if (error instanceof SyntaxError) return '接口未返回有效 JSON，请检查服务和代理配置'
  if (error instanceof TypeError) return '网络请求失败，请检查后端连接'
  return error instanceof Error ? error.message : '运行失败，请重试'
}

export function useAgentRun() {
  const [run, setRun] = useState<RunState>(initial)
  const current = useRef<AbortController | null>(null)

  useEffect(() => () => current.current?.abort(), [])

  function reset() {
    current.current?.abort()
    current.current = null
    setRun(initial)
  }

  async function start(agent: AgentFeature, mode: Mode, text: string, token: string) {
    if (current.current) return
    const controller = new AbortController()
    current.current = controller
    const started = performance.now()
    const duration = () => Math.round(performance.now() - started)
    const active = () => current.current === controller && !controller.signal.aborted
    setRun({ ...initial, status: 'running' })
    try {
      const raw = await runAgent({
        endpoints: agent.endpoints, mode, text, token, signal: controller.signal,
        onId: (id) => { if (active()) setRun((prev) => ({ ...prev, id })) },
        onEvent: (event) => {
          if (!active()) return
          setRun((prev) => ({
            ...prev, events: [...prev.events, event], partial: prev.partial + (event.delta ?? ''),
          }))
        },
      })
      if (active()) {
        const result = agent.decode(raw)
        const elapsed = duration()
        setRun((prev) => ({ ...prev, status: 'success', result, duration: elapsed }))
      }
    } catch (error) {
      if (!active()) return
      const elapsed = duration()
      setRun((prev) => ({ ...prev, status: 'error', error: explain(error), duration: elapsed }))
    } finally {
      if (current.current === controller) current.current = null
    }
  }

  function cancel() {
    current.current?.abort()
    current.current = null
    setRun((prev) => ({ ...prev, status: 'cancelled' }))
  }

  return { run, start, cancel, reset }
}
