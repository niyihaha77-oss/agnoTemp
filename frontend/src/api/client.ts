import { healthSchema, requestBody } from './protocol'
import type { Endpoints, Fields, Health, Mode, Protocol, StreamEvent } from './protocol'
import { readEventStream } from './stream'

export async function getHealth(signal: AbortSignal): Promise<Health> {
  const response = await fetch('/api/health', { signal, cache: 'no-store' })
  if (!response.ok) throw new Error('健康检查未通过')
  return healthSchema.parse(await response.json())
}

export class Unauthorized extends Error {
  constructor() { super('访问令牌无效，请重新输入') }
}

export async function getCatalog(signal: AbortSignal, token: string): Promise<unknown> {
  const response = await fetch('/api/v1/catalog', {
    signal, cache: 'no-store', redirect: 'error',
    headers: token ? { Authorization: 'Bearer ' + token } : {},
  })
  if (response.status === 401) throw new Unauthorized()
  if (!response.ok) throw new Error('获取入口清单失败')
  return response.json()
}

interface RunOptions {
  fields: Fields
  protocol: Protocol
  endpoints: Endpoints
  mode: Mode
  text: string
  token: string
  signal: AbortSignal
  onId: (id: string) => void
  onEvent: (event: StreamEvent) => void
}

function requestId(): string {
  const source = globalThis.crypto
  if (typeof source?.randomUUID === 'function') return source.randomUUID()
  // 普通内网 HTTP 下可能只有 getRandomValues。与服务端一样使用 32 位十六进制 ID。
  if (typeof source?.getRandomValues !== 'function') {
    throw new Error('浏览器无法生成请求 ID，请使用 HTTPS 或更换现代浏览器')
  }
  const bytes = source.getRandomValues(new Uint8Array(16))
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
}

export async function runAgent(options: RunOptions): Promise<unknown> {
  const { endpoints, mode, text, token, signal, onId, onEvent } = options
  const id = requestId()
  onId(id)
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: mode === 'stream' ? 'text/event-stream' : 'application/json',
    'X-Correlation-ID': id,
  }
  if (token) headers.Authorization = 'Bearer ' + token
  const response = await fetch(endpoints[mode], {
    method: 'POST', headers, signal, redirect: 'error',
    body: JSON.stringify(requestBody(mode, text, id, options.protocol, options.fields)),
  })
  onId(response.headers.get('x-correlation-id') || id)
  if (response.status === 401) throw new Unauthorized()
  if (response.status === 422) throw new Error('输入不符合接口要求，请检查正文、长度和附加参数')
  if (!response.ok) throw new Error('请求失败，HTTP ' + response.status + '。请用请求 ID 查看服务端日志')
  if (mode === 'json') return response.json()
  if (!response.body || !response.headers.get('content-type')?.startsWith('text/event-stream')) {
    throw new Error('未收到事件流，请检查服务地址')
  }
  return readEventStream(response.body, onEvent)
}
