import { describe, expect, it } from 'vitest'
import rules from '../../backend/app/resources/triage.json'
import { requestBody } from '../src/api/protocol'
import { briefSchema } from '../src/features/brief/contract'
import { teams, triageSchema } from '../src/features/triage/contract'

const ticket = {
  category: '账号访问', team: '身份与权限组', priority: 'P1',
  summary: '全员无法登录', next_steps: ['确认影响范围'],
}

describe('前后端约定', () => {
  it('生成不同的 JSON 和 AG-UI 请求', () => {
    expect(requestBody('json', '报销失败', '001')).toEqual({ text: '报销失败' })
    expect(requestBody('stream', '报销失败', '001')).toEqual({
      threadId: 'thread-001', runId: '001',
      messages: [{ id: 'm-001', role: 'user', content: '报销失败' }],
      state: {}, tools: [], context: [], forwardedProps: {},
    })
  })

  it('分诊结果的处理组和分类必须一致', () => {
    expect(triageSchema.parse(ticket)).toEqual(ticket)
    for (const change of [{ team: '服务台' }, { priority: 'P0' }, { next_steps: ['  '] }, { extra: 'x' }]) {
      expect(triageSchema.safeParse({ ...ticket, ...change }).success).toBe(false)
    }
  })

  it('所有分类只公开处理组，拒绝未注册分类', () => {
    expect(teams).toEqual(Object.fromEntries(
      Object.entries(rules).map(([category, rule]) => [category, rule.team]),
    ))
    for (const [category, rule] of Object.entries(rules)) {
      const result = { ...ticket, category, team: rule.team }
      expect(triageSchema.parse(result)).toEqual(result)
      expect(triageSchema.safeParse({ ...result, team: '错误组' }).success).toBe(false)
    }
    for (const category of ['未经配置', '__proto__', 'constructor']) {
      expect(triageSchema.safeParse({ ...ticket, category }).success).toBe(false)
    }
  })

  it('简报允许零条行动项，拒绝空白标题或行动项', () => {
    const output = { title: '项目例会', summary: '无后续任务', actions: [] }
    expect(briefSchema.parse(output)).toEqual(output)
    expect(briefSchema.safeParse({ ...output, title: ' ' }).success).toBe(false)
    expect(briefSchema.safeParse({ ...output, actions: [' '] }).success).toBe(false)
  })
})
