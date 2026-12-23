import { describe, expect, it } from 'vitest'
import type { StreamEvent } from '../src/api/protocol'
import { readEventStream } from '../src/api/stream'

function stream(source: string | Uint8Array) {
  const bytes = typeof source === 'string' ? new TextEncoder().encode(source) : source
  return new ReadableStream<Uint8Array>({
    start(controller) {
      // 每次只交付一个字节，强制跨中文字符、字段、CRLF 与事件边界。
      for (const byte of bytes) controller.enqueue(new Uint8Array([byte]))
      controller.close()
    },
  })
}

const start = 'data: {"type":"RUN_STARTED"}\r\n\r\n'
const end = 'data: {"type":"RUN_FINISHED"}\n\n'
const message = (delta: string) => 'data: ' + JSON.stringify({
  type: 'TEXT_MESSAGE_CONTENT', delta,
}) + '\r\n\r\n'

describe('AG-UI 事件解码', () => {
  it('还原中文分片，忽略心跳并保留事件顺序', async () => {
    const events: StreamEvent[] = []
    const input = ': ping\n\n' + start + message('{"内容":"验') + message('证码"}') + end
    const output = await readEventStream(stream(input), (event) => events.push(event))
    expect(output).toEqual({ 内容: '验证码' })
    expect(events.map((event) => event.type)).toEqual([
      'RUN_STARTED', 'TEXT_MESSAGE_CONTENT', 'TEXT_MESSAGE_CONTENT', 'RUN_FINISHED',
    ])
  })

  it('支持多行 data 和末尾无空行的事件', async () => {
    const data = start + 'data: {"type":"TEXT_MESSAGE_CONTENT",\ndata: "delta":"{}"}\n\n' + end.trim()
    expect(await readEventStream(stream(data), () => {})).toEqual({})
  })

  it('事件回调只含可展示的元数据，保留原始步骤名用于配对', async () => {
    const records: StreamEvent[] = []
    const step = 'data: {"type":"STEP_STARTED","stepName":"unsafe=private"}\n\n'
    const other = 'data: {"type":"private event","payload":"secret"}\n\n'
    const tool = 'data: {"type":"TOOL_CALL_ARGS","delta":"private-argument"}\n\n'
    const input = start + step + step.replace('STARTED', 'FINISHED') + other + tool
      + message('') + message('{"value":"private-result"}') + end
    const result = await readEventStream(stream(input), (event) => records.push(event))
    expect(result).toEqual({ value: 'private-result' })
    expect(records).toEqual([
      { type: 'RUN_STARTED' },
      { type: 'STEP_STARTED', stepName: '未显示步骤名' },
      { type: 'STEP_FINISHED', stepName: '未显示步骤名' },
      { type: 'OTHER' },
      { type: 'TOOL_CALL_ARGS' },
      { type: 'TEXT_MESSAGE_CONTENT' },
      { type: 'RUN_FINISHED' },
    ])
    await expect(readEventStream(stream(input.replace('unsafe=private', 'unsafe=other')),
      () => {})).rejects.toThrow('工作流步骤缺少开始事件')
  })

  it('拒绝 JSON 字符串中损坏的 UTF-8 字节，保留合法的替换字符', async () => {
    const text = start + message('{"title":"\uFFFD"}') + end
    expect(await readEventStream(stream(text), () => {})).toEqual({ title: '\uFFFD' })
    const bytes = new TextEncoder().encode(text)
    bytes[bytes.indexOf(0xef)] = 0xff
    await expect(readEventStream(stream(bytes), () => {})).rejects.toThrow(/UTF-8/)
  })

  it.each([
    [start + message('{}'), '未收到完成事件'],
    [start + 'data: {"type":"RUN_ERROR","message":"secret"}\n\n' + end, 'Agent 运行失败'],
    [message('{}') + end, '缺少开始标记'],
    [start + start + end, '重复'],
    [start + 'data: {"type":"TEXT_MESSAGE_CONTENT"}\n\n', '分片格式异常'],
  ])('拒绝不完整或错误的响应 %#', async (input, messageText) => {
    await expect(readEventStream(stream(input), () => {})).rejects.toThrow(messageText)
  })
})

it('保留工作流步骤名称，拒绝步骤字段缺失', async () => {
  const events: StreamEvent[] = []
  const step = 'data: {"type":"STEP_STARTED","stepName":"准备"}\n\n'
  const finish = 'data: {"type":"STEP_FINISHED","stepName":"准备"}\n\n'
  await readEventStream(stream(start + step + finish + message('{}') + end), (e) => events.push(e))
  expect(events[1]).toEqual({ type: 'STEP_STARTED', stepName: '准备' })
  expect(events[2]).toEqual({ type: 'STEP_FINISHED', stepName: '准备' })
  const named = (step + finish).replaceAll('准备', 'Validate input')
  const recorded: StreamEvent[] = []
  await readEventStream(stream(start + named + message('{}') + end), (e) => recorded.push(e))
  expect(recorded[1]).toEqual({ type: 'STEP_STARTED', stepName: 'Validate input' })
  expect(recorded[2]).toEqual({ type: 'STEP_FINISHED', stepName: 'Validate input' })
  await expect(readEventStream(stream(start + step.replace('stepName', 'other') + message('{}') + end),
    () => {})).rejects.toThrow(/步骤/)
})

it('校验协商后的运行标识，拒绝混入其他运行的终态', async () => {
  const frames = [
    { type: 'RUN_STARTED', runId: 'original' },
    { type: 'TEXT_MESSAGE_CONTENT', delta: '{}' },
    { type: 'RUN_FINISHED', runId: 'other' },
  ].map((frame) => 'data: ' + JSON.stringify(frame) + '\n\n').join('')
  await expect(readEventStream(stream(frames), () => {}, 'original')).rejects.toThrow(/运行 ID/)
})

it.each(['RUN_TIMEOUT', 'MODEL_UNAVAILABLE', 'OUTPUT_INVALID', 'STREAM_INTERRUPTED', 'private-code'])(
  '流式失败仅接收公开错误码 %s', async (code) => {
    const body = start + 'data: ' + JSON.stringify({ type: 'RUN_ERROR', code, message: 'private-reason' }) + '\n\n'
    const result = readEventStream(stream(body), () => {})
    await expect(result).rejects.toMatchObject({ code: code === 'private-code' ? 'RUN_FAILED' : code })
    await expect(result).rejects.not.toThrow(/private/)
  },
)

it('并行步骤可交错完成，拒绝无匹配或未闭合的步骤', async () => {
  const a = 'data: {"type":"STEP_STARTED","stepName":"A"}\n\n'
  const b = 'data: {"type":"STEP_STARTED","stepName":"B"}\n\n'
  const closeA = a.replace('STARTED', 'FINISHED')
  const closeB = b.replace('STARTED', 'FINISHED')
  const read = (steps: string) => readEventStream(stream(start + steps + message('{}') + end), () => {})
  expect(await read(a + b + closeA + closeB)).toEqual({})
  expect(await read(a + a + closeA + closeA)).toEqual({})
  for (const bad of [a, closeA + a, a + closeB, a + a + closeA]) {
    await expect(read(bad)).rejects.toThrow(/步骤/)
  }
})
