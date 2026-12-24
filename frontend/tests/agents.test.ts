import { expect, it } from 'vitest'
import type { StreamEvent } from '../src/api/protocol'
import { resolveCatalog } from '../src/features/catalog'
import { probe } from './probe'
import { agents, discoverAgents } from '../src/features/agents'
import { checkEntryProxies, proxyMatcher } from './liveService'
import {
  casesFor, expectCustomPreview, expectGenericPreview, expectWorkflowSteps,
  previewCases, previewInput, type ExpectedPreview,
} from './previewCases'

it('新增业务包按 ID 获得 JSON 和流式地址', () => {
  const feature = probe('probe')
  expect(feature.endpoints).toEqual({ json: '/api/probe', stream: '/api/probe/agui' })
})

it('自定义地址使用同源接口路径，避开调试台和健康检查', () => {
  const endpoints = { json: '/homework/review', stream: '/business/v1.1/agui' }
  expect(probe('probe', endpoints).endpoints).toEqual(endpoints)
  const similar = { json: '/metrics-v2', stream: '/traces_view/agui' }
  expect(probe('probe', similar).endpoints).toEqual(similar)
  for (const path of [
    '', 'relative', '//other.example', 'https://other.example/review', '/\\other.example',
    '/home', '/home/review', '/health', '/api/health', '/api/../home', '/api/%2e%2e/home',
    '/metrics', '/metrics/refresh', '/traces', '/traces/custom', '/trace_session_stats',
    '/teams/alpha/runs', '/agents', '/workflows', '/api/v1/catalog', '/docs', '/api//review', '/api/review/', '/api/review?source=app', '/api/review#preview',
  ]) {
    for (const mode of ['json', 'stream'] as const) {
      expect(() => probe('probe', { ...endpoints, [mode]: path }), path).toThrow(/Agent 路由/)
    }
  }
})

it('注册只接收已定义的 Agent，并检查目录、接口冲突和空清单', () => {
  const feature = probe('probe')
  const entry = './probe/index.tsx'
  expect(discoverAgents({ [entry]: feature })).toEqual([feature])
  expect(Reflect.set(feature, 'id', 'health')).toBe(false)
  expect(Reflect.set(feature.endpoints, 'json', '/api/health')).toBe(false)
  expect(() => discoverAgents({ [entry]: undefined })).toThrow(/defineAgent/)
  const invalid = { ...feature, id: 'health' }
  expect(() => discoverAgents({ './health/index.tsx': invalid })).toThrow(/defineAgent/)
  expect(() => discoverAgents({ './notes/index.tsx': feature })).toThrow(/目录/)
  expect(() => discoverAgents({ './probe/extra/index.tsx': feature })).toThrow(/目录/)
  expect(discoverAgents({})).toEqual([])
  expect(discoverAgents({ './probe.feature.tsx': feature })).toEqual([feature])
  expect(() => discoverAgents({ [entry]: feature, './probe.feature.tsx': feature })).toThrow(/重复/)
  const conflict = probe('notes', { json: feature.endpoints.stream, stream: '/api/notes/agui' })
  expect(() => discoverAgents({ [entry]: feature, './notes/index.tsx': conflict })).toThrow(/重复.*地址/)
})

it('Agent ID 必须可用作后端模块名和前端业务目录名', () => {
  for (const id of ['summary', 'data_review', 'review_v2', 'output', 'dist', 'constructor']) {
    expect(probe(id).endpoints.json).toBe('/api/' + id)
  }
  for (const id of [
    'data-review', 'Review', '2review', 'a__b', 'a_', 'class', 'con', 'com1', 'node_modules',
    'factory', 'runner', 'health', 'secret', 'secrets', 'credentials',
    'review_test', 'test_report', 'summary\n', '../private', '__proto__',
  ]) {
    expect(() => probe(id), id).toThrow(/Agent ID/)
  }
})

it('按顺序和 ID 排序，收录每一个业务目录', () => {
  const modules = import.meta.glob(['../src/features/*/index.tsx', '../src/features/*.feature.tsx'])
  const folders = Object.keys(modules).map((path) =>
    path.endsWith('/index.tsx') ? path.split('/').at(-2) : path.split('/').at(-1)?.split('.')[0])
  expect(agents.map((item) => item.id).sort()).toEqual(folders.sort())
  const sorted = discoverAgents({
    './beta/index.tsx': probe('beta'),
    './gamma/index.tsx': probe('gamma', undefined, 1),
    './alpha/index.tsx': probe('alpha'),
  })
  expect(sorted.map(({ id }) => id)).toEqual(['gamma', 'alpha', 'beta'])
  expect(sorted[0]?.endpoints).toEqual({ json: '/api/gamma', stream: '/api/gamma/agui' })
})

it('每个定制组件都有独立的页面预期，第一条使用默认示例', () => {
  for (const { id } of agents) expect(previewCases.has(id), id).toBe(true)
  for (const agent of agents) {
    expect(casesFor(agent.id)[0].text, agent.id).toBe(agent.example)
  }
  for (const [id, cases] of previewCases) {
    for (const sample of cases) {
      expect(previewInput(sample.text).submitted, id).not.toBe('')
      const views = sample.stream ? [sample, sample.stream] : [sample]
      for (const { expected, visible, absent = [] } of views) {
        expect(Object.keys(expected).length, id).toBeGreaterThan(0)
        expect(visible.length, id).toBeGreaterThan(0)
        for (const label of visible) {
          expect(label.trim(), id).not.toBe('')
          expect(absent, id).not.toContain(label)
        }
      }
    }
  }
})

it('Vite 开发和预览代理覆盖所有 Agent 接口，按路径段匹配', () => {
  checkEntryProxies(agents)
  for (const key of ['server', 'preview'] as const) {
    const matches = proxyMatcher(key)
    for (const path of ['/api/health', '/api/v1/catalog', '/agents', '/teams', '/workflows', '/docs', '/openapi.json?version=1']) {
      expect(matches(path), path).not.toHaveLength(0)
    }
    expect(matches('/home/index.html')).toEqual([])
    // 相似前缀可以单独注册，但不能误中其他接口的代理规则。
    for (const [path, similar] of [['/api', '/apiary'], ['/openapi.json', '/openapiXjson']] as const) {
      for (const rule of matches(path)) expect(matches(similar), similar).not.toContain(rule)
    }
  }
})

const group = {
  id: 'group', name: '协作', description: '团队协作', kind: 'team', protocol: 'agui',
  json_path: '/api/group', stream_path: '/api/group/agui',
}
const flow = {
  id: 'flow', name: '执行', description: '流程', kind: 'workflow', protocol: 'events',
  json_path: '/api/flow', stream_path: '/api/flow/events',
}

it('页面样例区分原始输入、文本框草稿和两种请求的正文', () => {
  expect(previewInput('\u3000\r\n  A  B\r\nC\rD\u3000')).toEqual({
    draft: '\u3000\n  A  B\nC\nD\u3000', submitted: 'A  B\nC\nD',
  })
  expect(previewInput('\u3000\r\n \t').submitted).toBe('')
  expect(previewInput('甲\n乙')).toEqual({ draft: '甲\n乙', submitted: '甲\n乙' })
})

it('定制预览按完整行检查必显、禁显和连续空格', () => {
  const view: ExpectedPreview = {
    expected: { value: 'A  B' }, visible: ['A  B'], absent: ['A B'],
  }
  expectCustomPreview('前文\n  A  B  \n后文', view, '保留空格')
  expect(() => expectCustomPreview('A B', view, '折叠空格')).toThrow(/折叠空格/)
  expect(() => expectCustomPreview('前缀A  B', view, '仅匹配片段')).toThrow(/仅匹配片段/)
  expect(() => expectCustomPreview('A  B\nA B', view, '含禁显行')).toThrow(/含禁显行/)
})

it('通用预览逐项核对完整 JSON，禁止内容出现在字段值内也会失败', () => {
  const view: ExpectedPreview = {
    expected: { value: 'A  B' }, visible: ['A  B'], absent: ['A B', '禁止显示'],
  }
  expectGenericPreview(JSON.stringify(view.expected, null, 2), view, '通用预览')
  const extra = JSON.stringify({ ...view.expected, other: '额外字段' })
  expect(() => expectGenericPreview(extra, view, '多余字段')).toThrow(/多余字段/)
  const nested = { ...view.expected, details: ['前缀禁止显示后缀'] }
  const text = JSON.stringify(nested, null, 2)
  expect(() => expectGenericPreview(text, { ...view, expected: nested }, '禁止片段')).toThrow(/禁止片段/)
})

it('部署页面逐项显示同名并行步骤，长流程只核对最近 64 组事件', () => {
  const events: StreamEvent[] = [
    { type: 'STEP_STARTED', stepId: 's1', stepName: '检查' },
    { type: 'STEP_STARTED', stepId: 's2', stepName: '检查' },
    { type: 'STEP_FINISHED', stepId: 's2', stepName: '检查' },
    { type: 'STEP_FINISHED', stepId: 's1', stepName: '检查' },
  ]
  const rows = [
    ['STEP_STARTED', 's1 · 检查'], ['STEP_STARTED', 's2 · 检查'],
    ['STEP_FINISHED', 's2 · 检查'], ['STEP_FINISHED', 's1 · 检查'],
  ]
  const steps = ['检查', '检查']
  expectWorkflowSteps(events, rows, steps, '并行')
  expect(() => expectWorkflowSteps([], [], steps, '漏发')).toThrow(/漏发/)
  expect(() => expectWorkflowSteps(events, [], undefined, '漏显')).toThrow(/漏显/)
  const repeated = rows.map(([type]) => [type!, 's1 · 检查'])
  expect(() => expectWorkflowSteps(events, repeated, steps, '重复编号')).toThrow(/重复编号/)
  expectWorkflowSteps([...events, ...Array(62).fill({ type: 'OTHER' })], rows.slice(2), steps, '截断')
})

it('通用页面按服务端清单检查 JSON 和流式代理', () => {
  const [entry] = resolveCatalog([{ ...group, json_path: '/api/摘要' }], [])
  if (!entry) throw new Error('缺少通用入口')
  checkEntryProxies([entry])
  for (const mode of ['json', 'stream'] as const) {
    // 使用页面保留前缀，避免与新业务自定义代理重名。
    const endpoints = { ...entry.endpoints, [mode]: '/home/unregistered/摘要' }
    expect(() => checkEntryProxies([{ ...entry, endpoints }])).toThrow(/未代理 group.*unregistered/)
  }
})

it('仅显示后端发布的入口，无业务组件时回退到结构化 JSON', () => {
  const local = probe('group')
  const entries = resolveCatalog([group, flow], [local, probe('offline')])
  expect(entries.map((x) => x.id)).toEqual(['group', 'flow'])
  expect(entries[0]?.inputLabel).toBe('group 输入')
  expect(entries[0]?.kind).toBe('team')
  expect(entries[1]?.protocol).toBe('events')
  expect(entries[1]?.endpoints.stream).toBe('/api/flow/events')
  expect(JSON.parse(entries[1]!.decode({ nested: ['ok'] }).json)).toEqual({ nested: ['ok'] })
  expect(() => entries[1]?.decode('未校验')).toThrow()
  expect(() => entries[0]?.decode({ malformed: true })).toThrow()
  expect(resolveCatalog([], [probe('offline')])).toEqual([])
})

it('拒绝清单中的非法 ID、冲突、跨域地址与不匹配的流式协议', () => {
  for (const bad of [
    { ...flow, id: group.id }, { ...flow, json_path: group.stream_path },
    { ...flow, id: 'bad_name_test' }, { ...flow, stream_path: '//elsewhere' },
    { ...flow, kind: 'hybrid' }, { ...flow, protocol: 'agui' },
    { ...flow, json_path: '/agents/alpha/runs' }, { ...flow, name: '' },
  ]) expect(() => resolveCatalog([group, bad], [])).toThrow()
})
