import { expect, it } from 'vitest'
import { z } from 'zod'
import { agents } from '../src/features/agents'
import { defineAgent } from '../src/features/defineAgent'

function minutes(id: string) {
  return defineAgent({
    id,
    name: '纪要',
    description: '生成纪要',
    icon: null,
    inputLabel: '会议内容',
    placeholder: '输入会议内容',
    example: '发布计划',
    schema: z.strictObject({ title: z.string() }),
    Result: () => null,
  })
}

it('新增业务包按 ID 获得 JSON 和流式地址', () => {
  const feature = minutes('minutes')
  expect(feature.endpoints).toEqual({ json: '/api/minutes', stream: '/api/minutes/agui' })
})

it('Agent ID 必须可用作后端模块名和前端业务目录名', () => {
  for (const id of ['summary', 'data_review', 'review_v2', 'output', 'dist', 'constructor']) {
    expect(minutes(id).endpoints.json).toBe('/api/' + id)
  }
  for (const id of [
    'data-review', 'Review', '2review', 'a__b', 'a_', 'class', 'con', 'com1', 'node_modules',
    'factory', 'health', 'review_test', 'test_report', 'summary\n', '../private', '__proto__',
  ]) {
    expect(() => minutes(id), id).toThrow(/Agent ID/)
  }
})

it('调试台保留默认顺序和已有接口，收录每一个业务目录', () => {
  const modules = import.meta.glob('../src/features/*/index.tsx')
  const folders = Object.keys(modules).map((path) => path.split('/').at(-2))
  expect(agents.map((item) => item.id).sort()).toEqual(folders.sort())
  expect(agents[0].id).toBe('triage')
  expect(agents[0].endpoints).toEqual({ json: '/api/triage', stream: '/api/triage/agui' })
  expect(agents[1]?.id).toBe('brief')
  expect(agents[1]?.endpoints).toEqual({ json: '/api/briefs', stream: '/agui' })
})
