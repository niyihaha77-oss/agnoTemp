import { z } from 'zod'

export const healthSchema = z.object({
  status: z.literal('ok'),
  profile: z.enum(['dev', 'test', 'prod']),
  provider: z.enum(['local', 'azure', 'openai']),
  auth_required: z.boolean(),
})

export type Health = z.infer<typeof healthSchema>
export type Mode = 'stream' | 'json'
export type Endpoints = Record<Mode, string>
export type Protocol = 'agui' | 'events'
// 仅为已知类型保留名称，扩展事件的内容与工具参数不进入运行诊断。
export const eventType = z.enum([
  'RUN_STARTED', 'RUN_FINISHED', 'RUN_ERROR', 'STEP_STARTED', 'STEP_FINISHED',
  'TEXT_MESSAGE_START', 'TEXT_MESSAGE_CONTENT', 'TEXT_MESSAGE_END',
  'TOOL_CALL_START', 'TOOL_CALL_ARGS', 'TOOL_CALL_END', 'TOOL_CALL_RESULT', 'CUSTOM', 'OTHER',
]).catch('OTHER')
export type StreamEvent = { type: z.infer<typeof eventType>; stepName?: string }

// 仅用本地文案构造，底层网络、解码和第三方异常原文不能传到页面。
export class RunError extends Error {}
export type Fields = Record<string, unknown>
export const MAX_INPUT = 6000

export function parseFields(source: string): Fields {
  if (!source.trim()) return {}
  const value: unknown = JSON.parse(source)
  if (!value || Array.isArray(value) || typeof value !== 'object'
    || ['text', '__proto__', 'prototype', 'constructor'].some((key) => Object.hasOwn(value, key))) {
    throw new Error('附加参数需为 JSON 对象，正文请使用输入框')
  }
  return Object.fromEntries(Object.entries(value))
}

export function requestBody(
  mode: Mode, text: string, id: string, protocol: Protocol = 'agui', fields: Fields = {},
) {
  if (mode === 'json' || protocol === 'events') return { ...fields, text }
  return {
    threadId: 'thread-' + id,
    runId: id,
    messages: [{ id: 'm-' + id, role: 'user', content: text }],
    state: {},
    tools: [],
    context: [],
    forwardedProps: {},
  }
}
