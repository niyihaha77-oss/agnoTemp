import { useEffect, useRef, useState } from 'react'
import { runAgent, Unauthorized } from '../api/client'
import { RunError, type Fields, type Mode, type StreamEvent } from '../api/protocol'
import type { Entry } from '../features/catalog'
import type { RunResult } from '../features/defineAgent'

type Status = 'idle' | 'running' | 'success' | 'cancelled' | 'error'
const eventLimit = 64

export interface RunState {
  status: Status
  id?: string
  httpStatus?: number
  duration?: number
  firstContentMs?: number
  chunks?: number
  result?: RunResult
  error?: string
  events: (StreamEvent & { offsetMs: number })[]
  truncated?: boolean
}

const initial: RunState = { status: 'idle', events: [] }

function explain(error: unknown) {
  if (error instanceof SyntaxError) return '接口未返回有效 JSON，请检查服务和代理配置'
  if (error instanceof TypeError) return '网络请求失败，请检查后端连接'
  return error instanceof RunError ? error.message : '运行失败，请用请求 ID 检查服务端日志'
}

export function useAgentRun(onUnauthorized: (message: string) => void) {
  const [run, setRun] = useState<RunState>(initial)
  const current = useRef<{
    controller: AbortController
    snapshot: () => { duration: number; chunks: number }
  } | null>(null)

  useEffect(() => () => current.current?.controller.abort(), [])

  function reset() {
    current.current?.controller.abort()
    current.current = null
    setRun(initial)
  }

  async function start(agent: Entry, mode: Mode, text: string, token: string, fields: Fields) {
    if (current.current) return
    const controller = new AbortController()
    const started = performance.now()
    const elapsed = () => Math.round(performance.now() - started)
    let chunks = 0
    let inText = false
    const snapshot = () => ({ duration: elapsed(), chunks })
    const pending = { controller, snapshot }
    current.current = pending
    const active = () => current.current === pending && !controller.signal.aborted
    setRun({ ...initial, status: 'running' })
    try {
      const raw = await runAgent({
        endpoints: agent.endpoints, mode, text, token, fields,
        protocol: agent.protocol, signal: controller.signal,
        onRequest: (id, httpStatus) => {
          if (active()) setRun((prev) => ({ ...prev, id, httpStatus }))
        },
        onEvent: ({ type, stepName }) => {
          if (!active()) return
          const textEvent = type === 'TEXT_MESSAGE_CONTENT'
          if (textEvent) {
            chunks++
            // 连续分片只更新计数，收到下一组事件或运行结束时再渲染。
            if (inText) return
          }
          inText = textEvent
          const offsetMs = elapsed()
          setRun((prev) => ({
            ...prev,
            firstContentMs: prev.firstContentMs ?? (textEvent ? offsetMs : undefined),
            truncated: prev.truncated || prev.events.length === eventLimit,
            events: [...prev.events, { type, stepName, offsetMs }].slice(-eventLimit),
          }))
        },
      })
      if (active()) {
        const result = agent.decode(raw)
        const stats = snapshot()
        setRun((prev) => ({ ...prev, ...stats, status: 'success', result }))
      }
    } catch (error) {
      if (!active()) return
      if (error instanceof Unauthorized) {
        onUnauthorized(error.message)
        return
      }
      const stats = snapshot()
      const message = explain(error)
      setRun((prev) => ({ ...prev, ...stats, status: 'error', error: message }))
    } finally {
      if (current.current === pending) current.current = null
    }
  }

  function cancel() {
    if (!current.current) return
    const stats = current.current.snapshot()
    current.current.controller.abort()
    current.current = null
    setRun((prev) => ({ ...prev, ...stats, status: 'cancelled' }))
  }

  return { run, start, cancel, reset }
}
