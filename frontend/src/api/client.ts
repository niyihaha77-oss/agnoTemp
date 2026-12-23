import { healthSchema, requestBody, RunError } from './protocol'
import type { Endpoints, Fields, Health, Mode, Protocol, StreamEvent } from './protocol'
import { readEventStream } from './stream'

export async function getHealth(signal: AbortSignal): Promise<Health> {
  const response = await fetch('/api/health', { signal, cache: 'no-store' })
  if (!response.ok) throw new Error('健康检查未通过')
  return healthSchema.parse(await response.json())
}

export class Unauthorized extends Error {
  constructor(id?: string) {
    super('访问令牌无效，请重新输入（HTTP 401' + (id ? '，请求 ID ' + id : '') + '）')
  }
}

// 对齐服务端的关联 ID 约束。代理返回的其他内容不能进入诊断或复制命令。
function responseId(response: Response, token: string) {
  const value = response.headers.get('x-correlation-id')
  return value && value !== token && /^[a-zA-Z0-9._-]{1,64}$/.test(value) ? value : undefined
}

export async function getCatalog(signal: AbortSignal, token: string): Promise<unknown> {
  const response = await fetch('/api/v1/catalog', {
    signal, cache: 'no-store', redirect: 'error',
    headers: token ? { Authorization: 'Bearer ' + token } : {},
  })
  if (response.status === 401) throw new Unauthorized(responseId(response, token))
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
  onRequest: (id: string, httpStatus?: number) => void
  onEvent: (event: StreamEvent) => void
}

function requestId(): string {
  const source = globalThis.crypto
  if (typeof source?.randomUUID === 'function') return source.randomUUID()
  // 普通内网 HTTP 下可能只有 getRandomValues。与服务端一样使用 32 位十六进制 ID。
  if (typeof source?.getRandomValues !== 'function') {
    throw new RunError('浏览器无法生成请求 ID，请使用 HTTPS 或更换现代浏览器')
  }
  const bytes = source.getRandomValues(new Uint8Array(16))
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
}

export async function runAgent(options: RunOptions): Promise<unknown> {
  const { endpoints, mode, text, token, signal, onRequest, onEvent } = options
  const id = requestId()
  onRequest(id)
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
  const correlationId = responseId(response, token) ?? id
  onRequest(correlationId, response.status)
  if (response.status === 401) throw new Unauthorized(correlationId)
  if (response.status === 422) throw new RunError('输入不符合接口要求，请检查正文、长度和附加参数')
  if (!response.ok) throw new RunError('请求失败，HTTP ' + response.status + '。请用请求 ID 查看服务端日志')
  if (mode === 'json') return response.json()
  if (!response.body || !response.headers.get('content-type')?.startsWith('text/event-stream')) {
    throw new RunError('未收到事件流，请检查服务地址')
  }
  return readEventStream(response.body, onEvent)
}
