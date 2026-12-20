import type { StreamEvent } from './protocol'

// 对浏览器按任意字节切分的响应做 UTF-8 解码，再按 SSE 空行划分事件。
export async function readAgui(
  body: ReadableStream<Uint8Array>,
  onEvent: (event: StreamEvent) => void,
): Promise<unknown> {
  const reader = body.getReader()
  const decoder = new TextDecoder('utf-8', { fatal: true })
  let buffer = ''
  let output = ''
  let started = false
  let finished = false
  let eof = false

  function accept(frame: string) {
    const data = frame.split(/\r?\n/).filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).trimStart()).join('\n')
    if (!data) return
    const event: unknown = JSON.parse(data)
    if (!event || typeof event !== 'object' || !('type' in event)
      || typeof event.type !== 'string' || finished) {
      throw new Error('事件流格式异常')
    }
    const { type } = event
    const delta = 'delta' in event ? event.delta : undefined
    if (type === 'RUN_ERROR') {
      onEvent({ type })
      throw new Error('Agent 运行失败，请查看服务端请求日志')
    }
    if (type === 'RUN_STARTED') {
      if (started) throw new Error('收到重复的运行开始事件')
      started = true
    }
    if (!started) throw new Error('事件流缺少开始标记')
    if (type === 'TEXT_MESSAGE_CONTENT') {
      if (typeof delta !== 'string') throw new Error('文本分片格式异常')
      output += delta
      onEvent({ type, delta })
    } else {
      onEvent({ type })
    }
    if (type === 'RUN_FINISHED') finished = true
  }

  try {
    while (!eof) {
      const { done, value } = await reader.read()
      eof = done
      try {
        buffer += decoder.decode(value, { stream: !done })
      } catch {
        throw new Error('事件流包含无效的 UTF-8 数据')
      }
      const frames = buffer.split(/\r?\n\r?\n/)
      buffer = frames.pop() ?? ''
      for (const frame of frames) accept(frame)
    }
    if (buffer.trim()) accept(buffer)
    if (!finished) throw new Error('连接提前结束，未收到完成事件')
    return JSON.parse(output) as unknown
  } finally {
    if (!eof) await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}
