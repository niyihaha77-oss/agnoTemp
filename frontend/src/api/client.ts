import { healthSchema, requestBody } from './protocol'
import type { Endpoints, Health, Mode, StreamEvent } from './protocol'
import { readAgui } from './stream'

export async function getHealth(signal: AbortSignal): Promise<Health> {
  const response = await fetch('/api/health', { signal, cache: 'no-store' })
  if (!response.ok) throw new Error('健康检查未通过')
  return healthSchema.parse(await response.json())
}

interface RunOptions {
  endpoints: Endpoints
  mode: Mode
  text: string
  token: string
  signal: AbortSignal
  onId: (id: string) => void
  onEvent: (event: StreamEvent) => void
}

export async function runAgent(options: RunOptions): Promise<unknown> {
  const { endpoints, mode, text, token, signal, onId, onEvent } = options
  const id = crypto.randomUUID()
  onId(id)
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: mode === 'stream' ? 'text/event-stream' : 'application/json',
    'X-Correlation-ID': id,
  }
  if (token) headers.Authorization = 'Bearer ' + token
  const response = await fetch(endpoints[mode], {
    method: 'POST', headers, signal, body: JSON.stringify(requestBody(mode, text, id)),
  })
  onId(response.headers.get('x-correlation-id') || id)
  if (response.status === 401) throw new Error('访问令牌无效，请重新输入')
  if (response.status === 422) throw new Error('输入不符合接口要求，请检查正文和长度')
  if (!response.ok) throw new Error('请求失败，HTTP ' + response.status + '。请用请求 ID 查看服务端日志')
  if (mode === 'json') return response.json()
  if (!response.body || !response.headers.get('content-type')?.startsWith('text/event-stream')) {
    throw new Error('未收到 AG-UI 事件流，请检查服务地址')
  }
  return readAgui(response.body, onEvent)
}
