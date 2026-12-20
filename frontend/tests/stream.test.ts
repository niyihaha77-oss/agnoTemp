import { describe, expect, it } from 'vitest'
import type { StreamEvent } from '../src/api/protocol'
import { readAgui } from '../src/api/stream'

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
    const output = await readAgui(stream(input), (event) => events.push(event))
    expect(output).toEqual({ 内容: '验证码' })
    expect(events.map((event) => event.type)).toEqual([
      'RUN_STARTED', 'TEXT_MESSAGE_CONTENT', 'TEXT_MESSAGE_CONTENT', 'RUN_FINISHED',
    ])
  })

  it('支持多行 data 和末尾无空行的事件', async () => {
    const data = start + 'data: {"type":"TEXT_MESSAGE_CONTENT",\ndata: "delta":"{}"}\n\n' + end.trim()
    expect(await readAgui(stream(data), () => {})).toEqual({})
  })

  it('拒绝 JSON 字符串中损坏的 UTF-8 字节，保留合法的替换字符', async () => {
    const text = start + message('{"title":"\uFFFD"}') + end
    expect(await readAgui(stream(text), () => {})).toEqual({ title: '\uFFFD' })
    const bytes = new TextEncoder().encode(text)
    bytes[bytes.indexOf(0xef)] = 0xff
    await expect(readAgui(stream(bytes), () => {})).rejects.toThrow(/UTF-8/)
  })

  it.each([
    [start + message('{}'), '未收到完成事件'],
    [start + 'data: {"type":"RUN_ERROR","message":"secret"}\n\n' + end, 'Agent 运行失败'],
    [message('{}') + end, '缺少开始标记'],
    [start + start + end, '重复'],
    [start + 'data: {"type":"TEXT_MESSAGE_CONTENT"}\n\n', '分片格式异常'],
  ])('拒绝不完整或错误的响应 %#', async (input, messageText) => {
    await expect(readAgui(stream(input), () => {})).rejects.toThrow(messageText)
  })
})
