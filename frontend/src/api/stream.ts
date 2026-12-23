import { eventType, parsePayload, RunError, runFailure, type StreamEvent } from './protocol'

type StreamOptions = (
  | { protocol: 'agui'; runId: string; threadId: string }
  | { protocol: 'events'; runId?: string; requireStepIds?: boolean }
) & {
  onHeartbeat?: () => void
  onActivity?: () => void
}

function invalid(reason: string): never {
  throw new RunError(reason, 'OUTPUT_INVALID')
}

function parseJson(text: string): unknown {
  try {
    return JSON.parse(text)
  } catch {
    // 浏览器的 SyntaxError 可能带上原始片段。
    invalid('事件流未返回有效 JSON，请检查服务和代理配置')
  }
}

// 新步骤流以运行内的实例 ID 配对。旧清单允许按同名步骤的未完成次数配对。
function stepTracker(requireIds: boolean) {
  const opened = new Map<string, string>()
  const seen = new Set<string>()
  const counts = new Map<string, number>()
  let identified = requireIds ? true : undefined
  return {
    accept(type: 'STEP_STARTED' | 'STEP_FINISHED', data: Record<string, unknown>): StreamEvent {
      const { stepName, stepId } = data
      if (typeof stepName !== 'string' || !stepName.trim()) invalid('步骤事件缺少名称')
      const name = /^[\p{L}\p{N}_.: -]{1,96}$/u.test(stepName) ? stepName : '未显示步骤名'
      identified ??= stepId !== undefined
      if (identified !== (stepId !== undefined)) invalid('步骤标识不一致')
      if (stepId !== undefined) {
        if (typeof stepId !== 'string' || !/^s[1-9]\d{0,8}$/.test(stepId)) invalid('步骤标识无效')
        if (type === 'STEP_STARTED') {
          if (seen.has(stepId)) invalid('步骤标识重复')
          seen.add(stepId)
          opened.set(stepId, stepName)
        } else {
          if (opened.get(stepId) !== stepName) invalid('步骤完成事件不匹配')
          opened.delete(stepId)
        }
        return { type, stepId, stepName: name }
      }
      const count = counts.get(stepName) ?? 0
      if (type === 'STEP_STARTED') counts.set(stepName, count + 1)
      else if (!count) invalid('工作流步骤缺少开始事件')
      else if (count === 1) counts.delete(stepName)
      else counts.set(stepName, count - 1)
      return { type, stepName: name }
    },
    complete() {
      if (opened.size || counts.size) invalid('工作流步骤尚未完成')
    },
  }
}

export async function readEventStream(
  body: ReadableStream<Uint8Array>,
  onEvent: (event: StreamEvent) => void,
  options: StreamOptions,
): Promise<unknown> {
  const reader = body.getReader()
  const decoder = new TextDecoder('utf-8', { fatal: true })
  const steps = options.protocol === 'events' ? stepTracker(!!options.requireStepIds) : undefined
  let output = ''
  let started = false
  let finished = false
  let eof = false
  let message: string | undefined
  let expectedRun = options.runId
  let finalText = false
  const messages = new Set<string>()

  function accept(data: string) {
    const raw = parseJson(data)
    if (!raw || typeof raw !== 'object' || !('type' in raw) || typeof raw.type !== 'string' || finished) {
      invalid('事件流格式异常')
    }
    const event = raw as Record<string, unknown>
    const type = eventType.parse(event.type)
    const boundary = type === 'RUN_STARTED' || type === 'RUN_FINISHED'
    // 无控制头的步骤流由服务端分配运行 ID。AG-UI 始终使用请求体中的两个标识。
    if (type === 'RUN_STARTED' && typeof event.runId === 'string') expectedRun ??= event.runId
    if ((boundary || 'runId' in event) && (!expectedRun?.trim() || event.runId !== expectedRun)) {
      invalid('事件流运行 ID 不匹配')
    }
    if (options.protocol === 'agui' && (boundary || 'threadId' in event) && event.threadId !== options.threadId) {
      invalid('事件流线程 ID 不匹配')
    }
    if (type === 'RUN_ERROR') {
      onEvent({ type })
      throw runFailure(event.code)
    }
    if (type === 'RUN_STARTED') {
      if (started) invalid('收到重复的运行开始事件')
      started = true
    }
    if (!started) invalid('事件流缺少开始标记')
    const { messageId, delta } = event
    if (finalText && type !== 'RUN_FINISHED') invalid('工作流最终结果后仍有事件')
    if (type === 'TEXT_MESSAGE_START') {
      if (steps || message || typeof messageId !== 'string'
        || !messageId.trim() || messages.has(messageId)) {
        invalid('消息开始事件无效或重复')
      }
      messages.add(messageId)
      message = messageId
    } else if (type === 'TEXT_MESSAGE_END') {
      if (!message || messageId !== message) invalid('消息结束事件不匹配')
      message = undefined
    } else if (type === 'TEXT_MESSAGE_CONTENT') {
      if (typeof delta !== 'string') invalid('文本分片格式异常')
      if (steps) {
        steps.complete()
        if ('messageId' in event || !delta) invalid('工作流最终结果格式异常')
        finalText = true
      } else if (!message || messageId !== message) {
        invalid('消息分片不匹配')
      }
      output += delta
      if (!delta) return
    } else if (type === 'STEP_STARTED' || type === 'STEP_FINISHED') {
      if (!steps) invalid('AG-UI 不接受工作流步骤事件')
      onEvent(steps.accept(type, event))
      return
    } else if (type === 'RUN_FINISHED') {
      steps?.complete()
      if (message) invalid('文本消息尚未完成')
      finished = true
    }
    onEvent({ type })
  }

  // SSE 支持 CR、LF 和 CRLF。跨读取边界的 CRLF 只能计为一次换行。
  let partial = ''
  let afterCR = false
  const data: string[] = []
  function line(text: string) {
    if (text === '' && data.length) {
      accept(data.join('\n'))
      data.length = 0
    } else if (text === ': ping') {
      options.onHeartbeat?.()
    } else if (text === 'data' || text.startsWith('data:')) {
      data.push(text.slice(5).replace(/^ /, ''))
    }
  }

  try {
    while (!eof) {
      const { done, value } = await reader.read()
      eof = done
      if (value?.length) options.onActivity?.()
      let chunk: string
      try {
        chunk = decoder.decode(value, { stream: !done })
      } catch {
        invalid('事件流包含无效的 UTF-8 数据')
      }
      if (!chunk) continue
      if (afterCR && chunk.startsWith('\n')) chunk = chunk.slice(1)
      afterCR = chunk.endsWith('\r')
      const lines = chunk.split(/\r\n|[\r\n]/)
      lines[0] = partial + lines[0]
      partial = lines.pop() ?? ''
      for (const text of lines) line(text)
    }
    if (partial) line(partial)
    line('')
    if (!finished) throw runFailure('STREAM_INTERRUPTED')
    return parsePayload(output)
  } finally {
    if (!eof) await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}
