import { describe, expect, it } from 'vitest'
import { healthSchema, requestBody, parseFields } from '../src/api/protocol'
import { probe } from './probe'

describe('前后端约定', () => {
  it('识别已支持的模型提供方，拒绝未知值', () => {
    const health = { status: 'ok', profile: 'dev', auth_required: false }
    for (const provider of ['local', 'azure', 'openai']) {
      expect(healthSchema.parse({ ...health, provider }).provider).toBe(provider)
    }
    expect(healthSchema.safeParse({ ...health, provider: 'unknown' }).success).toBe(false)
  })

  it('生成不同的 JSON 和 AG-UI 请求', () => {
    expect(requestBody('json', '中文输入', '001')).toEqual({ text: '中文输入' })
    expect(requestBody('stream', '中文输入', '001')).toEqual({
      threadId: 'thread-001', runId: '001',
      messages: [{ id: 'm-001', role: 'user', content: '中文输入' }],
      state: {}, tools: [], context: [], forwardedProps: {},
    })
  })

  it('按声明的输出契约解析，拒绝无效字段', () => {
    const feature = probe('probe')
    expect(JSON.parse(feature.decode({ value: 'ok' }).json)).toEqual({ value: 'ok' })
    for (const raw of [null, {}, { value: ' ' }, { value: 1 }, { value: 'ok', extra: 1 }]) {
      expect(() => feature.decode(raw)).toThrow(/响应字段不符合约定/)
    }
  })
})

it('Workflow 两种调用都发送校验字段，AG-UI 只发送正文', () => {
  const fields = parseFields('{"choice": "first"}')
  for (const mode of ['stream', 'json'] as const) {
    expect(requestBody(mode, '内容', '001', 'events', fields)).toEqual({ text: '内容', choice: 'first' })
  }
  expect(requestBody('stream', '内容', '001', 'agui', fields)).not.toHaveProperty('choice')
  for (const invalid of ['null', '[]', '1', '{"text":"覆盖"}', '{"__proto__":{}}', '{']) {
    expect(() => parseFields(invalid)).toThrow()
  }
})
