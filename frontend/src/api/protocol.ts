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
export type StreamEvent = { type: string; delta?: string; stepName?: string }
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
