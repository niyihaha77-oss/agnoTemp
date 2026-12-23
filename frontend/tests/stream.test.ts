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

const start = 'data: {"type":"RUN_STARTED","runId":"one"}\r\n\r\n'
const end = 'data: {"type":"RUN_FINISHED","runId":"one"}\n\n'
const workflow = { protocol: 'events' } as const
const agui = { protocol: 'agui', runId: 'one', threadId: 'first' } as const
const opened = start.replace('"}', '","threadId":"first"}')
const closed = end.replace('"}', '","threadId":"first"}')
const begin = 'data: {"type":"TEXT_MESSAGE_START","messageId":"m1"}\n\n'
const done = 'data: {"type":"TEXT_MESSAGE_END","messageId":"m1"}\n\n'
const message = (delta: string) => 'data: ' + JSON.stringify({
  type: 'TEXT_MESSAGE_CONTENT', delta,
}) + '\r\n\r\n'
const part = (delta: string) => message(delta).replace('"delta":', '"messageId":"m1","delta":')

describe('AG-UI 事件解码', () => {
  it('还原中文分片，忽略心跳并保留事件顺序', async () => {
    const events: StreamEvent[] = []
    const input = ': ping\n\n' + opened + begin + part('{"内容":"验') + part('证码"}') + done + closed
    const output = await readEventStream(stream(input), (event) => events.push(event), agui)
    expect(output).toEqual({ 内容: '验证码' })
    expect(events.map((event) => event.type)).toEqual([
      'RUN_STARTED', 'TEXT_MESSAGE_START', 'TEXT_MESSAGE_CONTENT', 'TEXT_MESSAGE_CONTENT',
      'TEXT_MESSAGE_END', 'RUN_FINISHED',
    ])
  })

  it('支持多行 data 和末尾无空行的事件', async () => {
    const data = start + 'data: {"type":"TEXT_MESSAGE_CONTENT",\ndata: "delta":"{}"}\n\n' + end.trim()
    expect(await readEventStream(stream(data), () => {}, workflow)).toEqual({})
  })

  it('事件回调只含可展示的元数据，保留原始步骤名用于配对', async () => {
    const records: StreamEvent[] = []
    const step = 'data: {"type":"STEP_STARTED","stepName":"unsafe=private"}\n\n'
    const other = 'data: {"type":"private event","payload":"secret"}\n\n'
    const tool = 'data: {"type":"TOOL_CALL_ARGS","delta":"private-argument"}\n\n'
    const input = start + step + step.replace('STARTED', 'FINISHED') + other + tool
      + message('{"value":"private-result"}') + end
    const result = await readEventStream(stream(input), (event) => records.push(event), workflow)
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
      () => {}, workflow)).rejects.toThrow('工作流步骤缺少开始事件')
  })

  it('拒绝 JSON 字符串中损坏的 UTF-8 字节，保留合法的替换字符', async () => {
    const text = start + message('{"title":"\uFFFD"}') + end
    expect(await readEventStream(stream(text), () => {}, workflow)).toEqual({ title: '\uFFFD' })
    const bytes = new TextEncoder().encode(text)
    bytes[bytes.indexOf(0xef)] = 0xff
    await expect(readEventStream(stream(bytes), () => {}, workflow)).rejects.toThrow(/UTF-8/)
  })

  it.each([
    [start + message('{}'), '未收到完成事件'],
    [start + 'data: {"type":"RUN_ERROR","message":"secret"}\n\n' + end, 'Agent 运行失败'],
    [message('{}') + end, '缺少开始标记'],
    [start + start + end, '重复'],
    [start + 'data: {"type":"TEXT_MESSAGE_CONTENT"}\n\n', '分片格式异常'],
  ])('拒绝不完整或错误的响应 %#', async (input, messageText) => {
    await expect(readEventStream(stream(input), () => {}, workflow)).rejects.toThrow(messageText)
  })
})

it('保留工作流步骤名称，拒绝步骤字段缺失', async () => {
  const events: StreamEvent[] = []
  const step = 'data: {"type":"STEP_STARTED","stepName":"准备"}\n\n'
  const finish = 'data: {"type":"STEP_FINISHED","stepName":"准备"}\n\n'
  await readEventStream(stream(start + step + finish + message('{}') + end), (e) => events.push(e), workflow)
  expect(events[1]).toEqual({ type: 'STEP_STARTED', stepName: '准备' })
  expect(events[2]).toEqual({ type: 'STEP_FINISHED', stepName: '准备' })
  const named = (step + finish).replaceAll('准备', 'Validate input')
  const recorded: StreamEvent[] = []
  await readEventStream(stream(start + named + message('{}') + end), (e) => recorded.push(e), workflow)
  expect(recorded[1]).toEqual({ type: 'STEP_STARTED', stepName: 'Validate input' })
  expect(recorded[2]).toEqual({ type: 'STEP_FINISHED', stepName: 'Validate input' })
  await expect(readEventStream(stream(start + step.replace('stepName', 'other') + message('{}') + end),
    () => {}, workflow)).rejects.toThrow(/步骤/)
})

it('校验协商后的运行标识，拒绝混入其他运行的终态', async () => {
  const frames = [
    { type: 'RUN_STARTED', runId: 'original' },
    { type: 'TEXT_MESSAGE_CONTENT', delta: '{}' },
    { type: 'RUN_FINISHED', runId: 'other' },
  ].map((frame) => 'data: ' + JSON.stringify(frame) + '\n\n').join('')
  await expect(readEventStream(stream(frames), () => {}, { ...workflow, runId: 'original' })).rejects.toThrow(/运行 ID/)
})

it.each(['RUN_TIMEOUT', 'MODEL_UNAVAILABLE', 'OUTPUT_INVALID', 'STREAM_INTERRUPTED', 'private-code'])(
  '流式失败仅接收公开错误码 %s', async (code) => {
    const body = start + 'data: ' + JSON.stringify({ type: 'RUN_ERROR', code, message: 'private-reason' }) + '\n\n'
    const result = readEventStream(stream(body), () => {}, workflow)
    await expect(result).rejects.toMatchObject({ code: code === 'private-code' ? 'RUN_FAILED' : code })
    await expect(result).rejects.not.toThrow(/private/)
  },
)

it('并行步骤可交错完成，拒绝无匹配或未闭合的步骤', async () => {
  const a = 'data: {"type":"STEP_STARTED","stepName":"A"}\n\n'
  const b = 'data: {"type":"STEP_STARTED","stepName":"B"}\n\n'
  const closeA = a.replace('STARTED', 'FINISHED')
  const closeB = b.replace('STARTED', 'FINISHED')
  const read = (steps: string) => readEventStream(stream(start + steps + message('{}') + end), () => {}, workflow)
  expect(await read(a + b + closeA + closeB)).toEqual({})
  expect(await read(a + a + closeA + closeA)).toEqual({})
  for (const bad of [a, closeA + a, a + closeB, a + a + closeA]) {
    await expect(read(bad)).rejects.toThrow(/步骤/)
  }
})

it('按步骤实例 ID 配对同名并行步骤，拒绝重复、混用和不匹配', async () => {
  const step = (stepId: unknown, finish = false, stepName = '校验') => 'data: ' + JSON.stringify({
    type: finish ? 'STEP_FINISHED' : 'STEP_STARTED', stepName, stepId,
  }) + '\n\n'
  const events: StreamEvent[] = []
  const read = (steps: string) => readEventStream(stream(start + steps + message('{}') + end),
    (event) => events.push(event), { ...workflow, requireStepIds: true })
  expect(await read(step('s1') + step('s2') + step('s2', true) + step('s1', true))).toEqual({})
  expect(events.filter((e) => e.stepId).map((e) => e.stepId)).toEqual(['s1', 's2', 's2', 's1'])
  for (const invalid of [
    step('s1') + step('s2', true),
    step('s1') + step('s1', true, '不同'),
    step('s1') + step('s1') + step('s1', true) + step('s1', true),
    (step('s1') + step('s1', true)).repeat(2),
    step('s1') + step(undefined, true),
    step(undefined) + step(undefined, true),
    step('private-identifier') + step('private-identifier', true),
  ]) await expect(read(invalid)).rejects.toThrow(/步骤/)
  expect(JSON.stringify(events)).not.toContain('private')
})

it('严格配对 AG-UI 消息，拒绝串线、重复和未闭合的消息', async () => {
  const frame = (type: string, messageId: string) =>
    'data: ' + JSON.stringify({ type, messageId, delta: '{}' }) + '\n\n'
  const open = frame('TEXT_MESSAGE_START', 'm1')
  const text = frame('TEXT_MESSAGE_CONTENT', 'm1')
  const close = frame('TEXT_MESSAGE_END', 'm1')
  const read = (body: string) => readEventStream(stream(opened + body + closed), () => {}, agui)
  expect(await read(open + text + close)).toEqual({})
  for (const invalid of [open + text, open + open + text + close, text + close,
    open + text.replace('m1', 'm2') + close, open + text + close.replace('m1', 'm2'),
    message(' ') + open + text + close, open + text + close + message(' ')]) {
    await expect(read(invalid)).rejects.toThrow(/消息/)
  }
})

it('识别跨字节的 CR、CRLF 与心跳注释，心跳不会进入文本或事件列表', async () => {
  const events: StreamEvent[] = []
  let heartbeats = 0
  const mixed = ': ping\r\n\r\n' + start + ': ping\r\r' + message('{"内容":"正常"}').replaceAll('\n', '\r') + end
  const value = await readEventStream(stream(mixed), (event) => events.push(event),
    { ...workflow, onHeartbeat: () => { heartbeats++ } })
  expect(value).toEqual({ 内容: '正常' })
  expect(heartbeats).toBe(2)
  expect(events.map((e) => e.type)).toEqual(['RUN_STARTED', 'TEXT_MESSAGE_CONTENT', 'RUN_FINISHED'])
})

it('拒绝其他运行的错误终态、消息片段和线程标识', async () => {
  const frame = (event: object) => 'data: ' + JSON.stringify(event) + '\n\n'
  const open = frame({ type: 'RUN_STARTED', runId: 'original', threadId: 'one' })
  const close = frame({ type: 'RUN_FINISHED', runId: 'original', threadId: 'one' })
  const read = (data: string) => readEventStream(stream(data), () => {}, {
    protocol: 'agui', runId: 'original', threadId: 'one',
  })
  await expect(read(open + frame({ type: 'RUN_ERROR', runId: 'other', code: 'RUN_CANCELLED' })))
    .rejects.toThrow(/运行 ID/)
  await expect(read(open + frame({ type: 'TEXT_MESSAGE_CONTENT', runId: 'other', delta: '{}' }) + close))
    .rejects.toThrow(/运行 ID/)
  await expect(read(open + begin + part('{}') + done + close.replace('one', 'two'))).rejects.toThrow(/线程 ID/)
})

it('未启用取消时也核对首尾标识，拒绝泄漏损坏帧和结果正文', async () => {
  const read = (data: string) => readEventStream(stream(data), () => {}, agui)
  const valid = opened + begin + part('{}') + done
  expect(await read(valid + closed)).toEqual({})
  await expect(read(valid + closed.replace('one', 'two'))).rejects.toThrow(/运行 ID/)
  await expect(read(valid + closed.replace('first', 'second'))).rejects.toThrow(/线程 ID/)
  for (const broken of ['data: private-frame\n\n', part('private-result')]) {
    const result = read(opened + begin + broken + done + closed)
    await expect(result).rejects.toMatchObject({ code: 'OUTPUT_INVALID' })
    await expect(result).rejects.not.toThrow(/private/)
  }
})
