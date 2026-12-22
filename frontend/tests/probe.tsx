import { z } from 'zod'
import type { Endpoints } from '../src/api/protocol'
import { defineAgent } from '../src/features/defineAgent'

export function probe(id: string, endpoints?: Endpoints, order = 100) {
  return defineAgent({
    id, order, endpoints, name: id, icon: null,
    description: '验证前端协议',
    inputLabel: id + ' 输入',
    placeholder: '输入文本',
    example: '初始内容',
    schema: z.strictObject({ value: z.string().trim().min(1) }),
    Result: ({ value }) => <strong>{value.value}</strong>,
  })
}
