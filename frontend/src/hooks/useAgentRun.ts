import { useEffect, useRef, useState } from 'react'
import { cancelRun, createControl, runAgent, Unauthorized } from '../api/client'
import { RunError, type ErrorCode, type Fields, type Mode, type RunCapabilities, type StreamEvent } from '../api/protocol'
import type { Entry } from '../features/catalog'
import type { RunResult } from '../features/defineAgent'

type Status = 'idle' | 'running' | 'cancelling' | 'completed' | 'cancelled' | 'failed' | 'timeout' | 'unknown'
const eventLimit = 64

export interface RunState {
  status: Status
  id?: string
  runId?: string
  connection?: 'connecting' | 'connected' | 'closed' | 'disconnected'
  code?: ErrorCode
  stopped?: boolean
  cancelWarning?: string
  httpStatus?: number
  duration?: number
  headersMs?: number
  firstEventMs?: number
  heartbeats?: number
  firstContentMs?: number
  chunks?: number
  result?: RunResult
  error?: string
  events: (StreamEvent & { offsetMs: number })[]
  truncated?: boolean
}

const initial: RunState = { status: 'idle', events: [] }

function explain(error: unknown) {
  if (error instanceof RunError) return error
  if (error instanceof SyntaxError) return new RunError('接口未返回有效 JSON，请检查服务和代理配置', 'OUTPUT_INVALID')
  return new RunError('网络请求中断，运行结果未确认，请检查后端连接和日志', 'STREAM_INTERRUPTED')
}

interface Pending {
  controller: AbortController
  snapshot: () => { duration: number; chunks: number; heartbeats: number }
  requestCancel?: () => Promise<void>
  cancelling?: boolean
}

export function useAgentRun(onUnauthorized: (message: string) => void, capabilities: RunCapabilities) {
  const [run, setRun] = useState<RunState>(initial)
  const current = useRef<Pending | null>(null)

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
    let heartbeats = 0
    let inText = false
    const snapshot = () => ({ duration: elapsed(), chunks, heartbeats })
    const pending: Pending = { controller, snapshot }
    current.current = pending
    const active = () => current.current === pending && !controller.signal.aborted
    setRun({ ...initial, status: 'running', connection: 'connecting' })
    try {
      const control = capabilities.canCancel ? createControl(agent.kind, agent.id) : undefined
      if (control) pending.requestCancel = () => cancelRun(control, token, controller.signal)
      const raw = await runAgent({
        endpoints: agent.endpoints, mode, text, token, fields, control, capabilities,
        protocol: agent.protocol, signal: controller.signal,
        onRequest: (id, httpStatus, runId) => {
          const headersMs = httpStatus ? elapsed() : undefined
          if (active()) setRun((prev) => ({
            ...prev, id, httpStatus, runId, headersMs, connection: httpStatus ? 'connected' : 'connecting',
          }))
        },
        onHeartbeat: () => { heartbeats++ },
        onEvent: ({ type, stepName, stepId }) => {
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
            firstEventMs: prev.firstEventMs ?? offsetMs,
            firstContentMs: prev.firstContentMs ?? (textEvent ? offsetMs : undefined),
            truncated: prev.truncated || prev.events.length === eventLimit,
            events: [...prev.events, { type, stepName, stepId, offsetMs }].slice(-eventLimit),
          }))
        },
      })
      if (active()) {
        const result = agent.decode(raw)
        const stats = snapshot()
        setRun((prev) => ({ ...prev, ...stats, status: 'completed', connection: 'closed', result, cancelWarning: undefined }))
      }
    } catch (error) {
      if (!active()) return
      if (error instanceof Unauthorized) {
        onUnauthorized(error.message)
        return
      }
      const stats = snapshot()
      const { message, code } = explain(error)
      const status: Status = code === 'RUN_CANCELLED' ? 'cancelled' : code === 'RUN_TIMEOUT' ? 'timeout'
        : code === 'STREAM_INTERRUPTED' || code === 'TRANSPORT_TIMEOUT' ? 'unknown' : 'failed'
      setRun((prev) => ({
        ...prev, ...stats, status, code, error: message, cancelWarning: undefined,
        connection: status === 'unknown' ? 'disconnected' : 'closed',
      }))
    } finally {
      if (current.current === pending) current.current = null
    }
  }

  async function cancel() {
    const pending = current.current
    if (!pending?.requestCancel || pending.cancelling) return
    pending.cancelling = true
    setRun((prev) => ({ ...prev, status: 'cancelling', cancelWarning: undefined }))
    try {
      await pending.requestCancel()
      // 202 仅代表受理，原请求负责确认取消、完成或失败。
    } catch {
      if (current.current !== pending) return
      pending.cancelling = false
      setRun((prev) => ({
        ...prev, status: 'running', cancelWarning: '取消请求未确认，仍在接收响应。可重试取消或仅停止接收。',
      }))
    }
  }

  function stopReceiving() {
    if (!current.current) return
    const stats = current.current.snapshot()
    current.current.controller.abort()
    current.current = null
    setRun((prev) => ({
      ...prev, ...stats, status: 'unknown', stopped: true, connection: 'disconnected', cancelWarning: undefined,
    }))
  }

  return { run, start, cancel, stopReceiving, reset }
}
