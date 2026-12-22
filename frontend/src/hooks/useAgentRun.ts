import { useEffect, useRef, useState } from 'react'
import { runAgent, Unauthorized } from '../api/client'
import type { Fields, Mode, StreamEvent } from '../api/protocol'
import type { Entry } from '../features/catalog'
import type { RunResult } from '../features/defineAgent'

type Status = 'idle' | 'running' | 'success' | 'cancelled' | 'error'
export interface RunState {
  status: Status
  id?: string
  duration?: number
  result?: RunResult
  error?: string
  events: StreamEvent[]
}

const initial: RunState = { status: 'idle', events: [] }

function explain(error: unknown) {
  if (error instanceof SyntaxError) return '接口未返回有效 JSON，请检查服务和代理配置'
  if (error instanceof TypeError) return '网络请求失败，请检查后端连接'
  return error instanceof Error ? error.message : '运行失败，请重试'
}

export function useAgentRun(onUnauthorized: () => void) {
  const [run, setRun] = useState<RunState>(initial)
  const current = useRef<AbortController | null>(null)

  useEffect(() => () => current.current?.abort(), [])

  function reset() {
    current.current?.abort()
    current.current = null
    setRun(initial)
  }

  async function start(agent: Entry, mode: Mode, text: string, token: string, fields: Fields) {
    if (current.current) return
    const controller = new AbortController()
    current.current = controller
    const started = performance.now()
    const duration = () => Math.round(performance.now() - started)
    const active = () => current.current === controller && !controller.signal.aborted
    setRun({ ...initial, status: 'running' })
    try {
      const raw = await runAgent({
        endpoints: agent.endpoints, mode, text, token, fields,
        protocol: agent.protocol, signal: controller.signal,
        onId: (id) => { if (active()) setRun((prev) => ({ ...prev, id })) },
        onEvent: (event) => {
          if (!active()) return
          setRun((prev) => ({
            ...prev, events: [...prev.events, { type: event.type, stepName: event.stepName }],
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
      if (error instanceof Unauthorized) {
        onUnauthorized()
        return
      }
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
