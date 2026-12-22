import { expect } from 'vitest'
import { z } from 'zod'
import { healthSchema } from '../src/api/protocol'
import { agents } from '../src/features/agents'
import { resolveCatalog } from '../src/features/catalog'
import { previewCases } from './previewCases'

// 两种联调都先确认本机端口、免令牌 local 服务、注册表和路由，再发送示例。
export async function localService(port: string | undefined) {
  if (!port || !/^\d{1,5}$/.test(port) || Number(port) < 1 || Number(port) > 65535) {
    throw new Error('AGENT_TEST_PORT 必须是本机端口')
  }
  const base = 'http://127.0.0.1:' + Number(port)
  const probe = await fetch(base + '/api/health', { redirect: 'error' })
  expect(probe.ok).toBe(true)
  const health = healthSchema.parse(await probe.json())
  expect(health.provider).toBe('local')
  expect(health.auth_required).toBe(false)
  const catalog = await fetch(base + '/api/v1/catalog', { redirect: 'error' })
  expect(catalog.ok).toBe(true)
  const entries = resolveCatalog(await catalog.json(), agents)
  const ids = entries.map(({ id }) => id).sort()
  expect([...previewCases.keys()].sort()).toEqual(ids)
  for (const { id } of agents) expect(ids).toContain(id)
  const schema = await fetch(base + '/openapi.json', { redirect: 'error' })
  expect(schema.ok).toBe(true)
  const { paths } = z.object({ paths: z.record(z.string(), z.unknown()) }).parse(await schema.json())
  for (const { endpoints } of entries) {
    expect(paths[endpoints.json]).toHaveProperty('post')
    expect(paths[endpoints.stream]).toHaveProperty('post')
  }
  return { base, entries }
}
