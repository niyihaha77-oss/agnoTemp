import type { ComponentType, ReactNode } from 'react'
import type { ZodType } from 'zod'
import type { Endpoints } from '../api/protocol'

interface Feature<T> {
  id: string
  name: string
  icon: ReactNode
  description: string
  inputLabel: string
  placeholder: string
  example: string
  order?: number
  endpoints?: Endpoints
  schema: ZodType<T>
  Result: ComponentType<{ value: T }>
}

// 保持每个业务组件和对应的 Zod 输出类型绑定，页面只消费校验后的展示结果。
export function defineAgent<T>({ schema, Result, endpoints, order = 100, ...meta }: Feature<T>) {
  const json = '/api/' + meta.id
  return {
    ...meta,
    order,
    endpoints: endpoints ?? { json, stream: json + '/agui' },
    decode(raw: unknown) {
      const result = schema.safeParse(raw)
      if (!result.success) throw new Error('响应字段不符合约定，请核对前后端的输出结构')
      return { json: JSON.stringify(result.data, null, 2), preview: <Result value={result.data} /> }
    },
  }
}

export type AgentFeature = ReturnType<typeof defineAgent>
export type RunResult = ReturnType<AgentFeature['decode']>
