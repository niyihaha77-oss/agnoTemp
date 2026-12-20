// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { z } from 'zod'
import { App } from '../src/app/App'
import { healthSchema } from '../src/api/protocol'
import { agents } from '../src/features/agents'
import { installLayoutMocks } from './dom'

const port = process.env.AGENT_TEST_PORT
afterEach(cleanup)

// 仅在显式指定本机端口时联调，不向 Azure 或需凭据的服务发送样本。
it.runIf(port)('通过真实代理运行工单分诊流和会议简报 JSON', async () => {
  if (!port || !/^\d{1,5}$/.test(port) || Number(port) < 1 || Number(port) > 65535) {
    throw new Error('AGENT_TEST_PORT 必须是本机端口')
  }
  const base = 'http://127.0.0.1:' + port
  const http = fetch
  const probe = await http(base + '/api/health', { redirect: 'error' })
  const health = healthSchema.parse(await probe.json())
  expect(health.provider).toBe('local')
  expect(health.auth_required).toBe(false)
  const catalog = await http(base + '/agents', { redirect: 'error' })
  expect(catalog.ok).toBe(true)
  const online = z.array(z.object({ id: z.string() })).parse(await catalog.json())
  expect(agents.map(({ id }) => id).sort()).toEqual(online.map(({ id }) => id).sort())
  const schema = await http(base + '/openapi.json', { redirect: 'error' })
  expect(schema.ok).toBe(true)
  const { paths } = z.object({ paths: z.record(z.string(), z.unknown()) }).parse(await schema.json())
  for (const { endpoints } of agents) {
    expect(paths[endpoints.json]).toHaveProperty('post')
    expect(paths[endpoints.stream]).toHaveProperty('post')
  }
  installLayoutMocks()
  vi.stubGlobal('fetch', (path: string, init?: RequestInit) =>
    http(base + path, { ...init, redirect: 'error' }),
  )

  const user = userEvent.setup()
  render(<App />)
  await screen.findByText(/本地模型/)
  for (const { name } of agents) expect(screen.getByText(name)).toBeTruthy()
  const exercise = process.env.TRIAGE_EXERCISE === '1'
  const source = screen.getByLabelText('工单内容')
  if (exercise) expect((source as HTMLTextAreaElement).value).toBe('VPN 连接失败')
  else fireEvent.change(source, { target: { value: '全员无法登录' } })
  await user.click(screen.getByRole('button', { name: /运行 Agent/ }))
  await screen.findByText(exercise ? '网络运维组' : '身份与权限组')
  if (exercise) expect(screen.getByText(/VPN\s*网关/)).toBeTruthy()
  expect(screen.getByText(exercise ? 'P2 · 优先' : 'P1 · 紧急')).toBeTruthy()
  await user.click(screen.getByRole('tab', { name: '事件流' }))
  expect(screen.getByText('RUN_FINISHED')).toBeTruthy()
  await user.click(screen.getByText('会议简报'))
  await user.click(screen.getByText('HTTP JSON'))
  fireEvent.change(screen.getByLabelText('会议记录'), { target: { value: '会议结束。待办：整理手册。' } })
  await user.click(screen.getByRole('button', { name: /运行 Agent/ }))
  await screen.findByText('整理手册')
  expect(screen.getByText('已完成')).toBeTruthy()
})
