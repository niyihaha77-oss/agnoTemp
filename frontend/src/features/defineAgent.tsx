import type { ComponentType, ReactNode } from 'react'
import type { ZodType } from 'zod'
import type { AgentIdRules } from '../../vite.config'
import { RunError, type Endpoints } from '../api/protocol'

declare const __AGENT_ID_RULES__: AgentIdRules
const { pattern, reservedNames, reservedParts, routePattern } = __AGENT_ID_RULES__
const idPattern = new RegExp(pattern)
const apiPath = new RegExp(routePattern)
const definitions = new WeakSet<object>()

export function validateAgentId(id: string) {
  if (typeof id !== 'string' || !idPattern.test(id)) {
    throw new Error(`无效的 Agent ID · ${id}，请使用小写蛇形命名，如 data_review`)
  }
  if (reservedNames.includes(id) || id.split('_').some((part) => reservedParts.includes(part))) {
    throw new Error(`无效的 Agent ID · ${id} 使用了保留名称或测试标记`)
  }
}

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
  validateAgentId(meta.id)
  const json = '/api/' + meta.id
  const routes = endpoints ? { ...endpoints } : { json, stream: json + '/agui' }
  validateRoutes(routes)
  const feature = Object.freeze({
    ...meta,
    customRoutes: endpoints !== undefined,
    order,
    endpoints: Object.freeze(routes),
    decode(raw: unknown) {
      const result = schema.safeParse(raw)
      if (!result.success) throw new RunError('响应字段不符合约定，请核对前后端的输出结构', 'OUTPUT_INVALID')
      return { json: JSON.stringify(result.data, null, 2), preview: <Result value={result.data} /> }
    },
  })
  definitions.add(feature)
  return feature
}

export function validateRoutes(routes: Endpoints) {
  if (!apiPath.test(routes.json) || !apiPath.test(routes.stream)) {
    throw new Error('无效的 Agent 路由，请使用独立的同源绝对路径，如 /api/data_review')
  }
}

export type AgentFeature = ReturnType<typeof defineAgent>
export type RunResult = ReturnType<AgentFeature['decode']>

// 注册时只接受工厂创建的只读定义，避免重复解析 ID 或放行手写对象。
export function isDefinedAgent(value: unknown): value is AgentFeature {
  return typeof value === 'object' && value !== null && definitions.has(value)
}
