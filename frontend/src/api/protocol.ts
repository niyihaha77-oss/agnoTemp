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
export type StreamEvent = { type: string; delta?: string }
export const MAX_INPUT = 6000

export function requestBody(mode: Mode, text: string, id: string) {
  if (mode === 'json') return { text }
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
