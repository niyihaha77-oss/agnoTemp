import { expect, it } from 'vitest'
import { z } from 'zod'
import type { Endpoints } from '../src/api/protocol'
import { agents, discoverAgents } from '../src/features/agents'
import { defineAgent } from '../src/features/defineAgent'
import viteConfig from '../vite.config'
import { casesFor, previewCases } from './previewCases'

function minutes(id: string, endpoints?: Endpoints) {
  return defineAgent({
    id,
    endpoints,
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

it('自定义地址使用同源接口路径，避开调试台和健康检查', () => {
  const endpoints = { json: '/homework/review', stream: '/business/v1.1/agui' }
  expect(minutes('minutes', endpoints).endpoints).toEqual(endpoints)
  for (const path of [
    '', 'relative', '//other.example', 'https://other.example/review', '/\\other.example',
    '/home', '/home/review', '/health', '/api/health', '/api/../home', '/api/%2e%2e/home',
    '/api//review', '/api/review/', '/api/review?source=app', '/api/review#preview',
  ]) {
    for (const mode of ['json', 'stream'] as const) {
      expect(() => minutes('minutes', { ...endpoints, [mode]: path }), path).toThrow(/Agent 路由/)
    }
  }
})

it('注册只接收已定义的 Agent，并检查目录、接口冲突和空清单', () => {
  const feature = minutes('minutes')
  const entry = './minutes/index.tsx'
  expect(discoverAgents({ [entry]: feature })).toEqual([feature])
  expect(Reflect.set(feature, 'id', 'health')).toBe(false)
  expect(Reflect.set(feature.endpoints, 'json', '/api/health')).toBe(false)
  expect(() => discoverAgents({ [entry]: undefined })).toThrow(/defineAgent/)
  const invalid = { ...feature, id: 'health' }
  expect(() => discoverAgents({ './health/index.tsx': invalid })).toThrow(/defineAgent/)
  expect(() => discoverAgents({ './notes/index.tsx': feature })).toThrow(/目录/)
  expect(() => discoverAgents({ './minutes/extra/index.tsx': feature })).toThrow(/目录/)
  expect(() => discoverAgents({})).toThrow(/未找到/)
  const conflict = minutes('notes', { json: feature.endpoints.stream, stream: '/api/notes/agui' })
  expect(() => discoverAgents({ [entry]: feature, './notes/index.tsx': conflict })).toThrow(/重复.*地址/)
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

it('每个 Agent 都有独立的页面预期，第一条使用默认示例', () => {
  expect([...previewCases.keys()].sort()).toEqual(agents.map(({ id }) => id).sort())
  for (const agent of agents) {
    const cases = casesFor(agent.id)
    expect(cases[0].text, agent.id).toBe(agent.example)
    for (const { text, expected, visible, absent = [] } of cases) {
      expect(text.trim(), agent.id).not.toBe('')
      expect(Object.keys(expected).length, agent.id).toBeGreaterThan(0)
      expect(visible.length, agent.id).toBeGreaterThan(0)
      for (const label of visible) {
        expect(label.trim(), agent.id).not.toBe('')
        expect(absent, agent.id).not.toContain(label)
      }
    }
  }
})

it('Vite 开发和预览代理覆盖所有 Agent 接口，按路径段匹配', () => {
  const config = viteConfig({ command: 'serve', mode: 'development' })
  for (const key of ['server', 'preview'] as const) {
    const rules = Object.keys(config[key]?.proxy ?? {})
    const matches = (url: string) => rules.filter((rule) =>
      rule.startsWith('^') ? new RegExp(rule).test(url) : url.startsWith(rule))
    for (const { id, endpoints } of agents) {
      for (const path of Object.values(endpoints)) {
        expect(matches(path), `${key} 未代理 ${id} 的 ${path}，请检查 vite.config.ts`).not.toHaveLength(0)
      }
    }
    for (const path of ['/api/health', '/agents', '/agui', '/docs', '/openapi.json?version=1']) {
      expect(matches(path), path).not.toHaveLength(0)
    }
    expect(matches('/home/index.html')).toEqual([])
    // 相似前缀可以单独注册，但不能误中其他接口的代理规则。
    for (const [path, similar] of [['/api', '/apiary'], ['/openapi.json', '/openapiXjson']] as const) {
      for (const rule of matches(path)) expect(matches(similar), similar).not.toContain(rule)
    }
  }
})
