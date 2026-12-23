import { eventType, RunError, runFailure, type StreamEvent } from './protocol'

// 对浏览器按任意字节切分的响应做 UTF-8 解码，再按 SSE 空行划分事件。
export async function readEventStream(
  body: ReadableStream<Uint8Array>,
  onEvent: (event: StreamEvent) => void,
  runId?: string,
): Promise<unknown> {
  const reader = body.getReader()
  const decoder = new TextDecoder('utf-8', { fatal: true })
  let buffer = ''
  let output = ''
  let started = false
  let finished = false
  let eof = false
  const activeSteps = new Map<string, number>()

  function accept(frame: string) {
    const data = frame.split(/\r?\n/).filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).trimStart()).join('\n')
    if (!data) return
    const event: unknown = JSON.parse(data)
    if (!event || typeof event !== 'object' || !('type' in event)
      || typeof event.type !== 'string' || finished) {
      throw new RunError('事件流格式异常')
    }
    const type = eventType.parse(event.type)
    if (runId && (type === 'RUN_STARTED' || type === 'RUN_FINISHED')
      && (!('runId' in event) || event.runId !== runId)) {
      throw new RunError('事件流运行 ID 不匹配', 'OUTPUT_INVALID')
    }
    const delta = 'delta' in event ? event.delta : undefined
    if (type === 'RUN_ERROR') {
      onEvent({ type })
      throw runFailure('code' in event ? event.code : undefined)
    }
    if (type === 'RUN_STARTED') {
      if (started) throw new RunError('收到重复的运行开始事件')
      started = true
    }
    if (!started) throw new RunError('事件流缺少开始标记')
    if (type === 'TEXT_MESSAGE_CONTENT') {
      if (typeof delta !== 'string') throw new RunError('文本分片格式异常')
      output += delta
      if (delta) onEvent({ type })
    } else if (type === 'STEP_STARTED' || type === 'STEP_FINISHED') {
      if (!('stepName' in event) || typeof event.stepName !== 'string' || !event.stepName.trim()) {
        throw new RunError('步骤事件缺少名称')
      }
      const { stepName } = event
      // 并行或循环中可能多次出现同名步骤，每次完成都要有对应的开始。
      const count = activeSteps.get(stepName) ?? 0
      if (type === 'STEP_STARTED') activeSteps.set(stepName, count + 1)
      else if (!count) throw new RunError('工作流步骤缺少开始事件')
      else if (count === 1) activeSteps.delete(stepName)
      else activeSteps.set(stepName, count - 1)
      const name = /^[\p{L}\p{N}_.: -]{1,96}$/u.test(stepName) ? stepName : '未显示步骤名'
      onEvent({ type, stepName: name })
    } else {
      onEvent({ type })
    }
    if (type === 'RUN_FINISHED') {
      if (activeSteps.size) throw new RunError('工作流步骤尚未完成')
      finished = true
    }
  }

  try {
    while (!eof) {
      const { done, value } = await reader.read()
      eof = done
      try {
        buffer += decoder.decode(value, { stream: !done })
      } catch {
        throw new RunError('事件流包含无效的 UTF-8 数据')
      }
      const frames = buffer.split(/\r?\n\r?\n/)
      buffer = frames.pop() ?? ''
      for (const frame of frames) accept(frame)
    }
    if (buffer.trim()) accept(buffer)
    if (!finished) throw runFailure('STREAM_INTERRUPTED')
    return JSON.parse(output) as unknown
  } finally {
    if (!eof) await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}
