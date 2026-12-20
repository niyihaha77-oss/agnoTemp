// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { App } from '../src/app/App'
import { agents } from '../src/features/agents'
import { installLayoutMocks } from './dom'
import { localService } from './liveService'
import { casesFor } from './previewCases'

const port = process.env.AGENT_TEST_PORT
afterEach(cleanup)

// 仅在显式指定本机端口时联调，不向 Azure 或需凭据的服务发送样本。
async function openWorkbench() {
  const base = await localService(port)
  const http = fetch
  installLayoutMocks()
  vi.stubGlobal('fetch', (path: string, init?: RequestInit) =>
    http(base + path, { ...init, redirect: 'error' }),
  )

  render(<App />)
  await screen.findByText(/本地模型/)
  for (const { name } of agents) expect(screen.getByText(name)).toBeTruthy()
  return userEvent.setup()
}

it.runIf(port)('通过真实代理运行工单分诊流和会议简报 JSON', async () => {
  const user = await openWorkbench()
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

// 其他业务直接复用各自的首条页面样例，每个 Agent 独立运行。
for (const agent of agents) {
  if (agent.id === 'brief' || agent.id === 'triage') continue
  it.runIf(port)(`通过真实代理运行 ${agent.id} 的默认流式样例`, async () => {
    const [sample] = casesFor(agent.id)
    const user = await openWorkbench()
    await user.click(screen.getByText(agent.name))
    expect(screen.getByLabelText(agent.inputLabel)).toHaveProperty('value', sample.text)
    await user.click(screen.getByRole('button', { name: /运行 Agent/ }))
    const panel = screen.getByRole('region', { name: '运行结果' })
    const output = within(panel)
    await output.findByText('已完成', { selector: '.succeeded' })
    // 业务文案也可能是「已完成」，只在结果正文内匹配样例。
    const preview = panel.querySelector<HTMLElement>('.output-body')
    if (!preview) throw new Error('未找到结果预览')
    const result = within(preview)
    for (const text of sample.visible) expect(result.getAllByText(text).length).toBeGreaterThan(0)
    for (const text of sample.absent ?? []) expect(result.queryByText(text)).toBeNull()
    await user.click(output.getByRole('tab', { name: '事件流' }))
    expect(output.getByText('RUN_FINISHED')).toBeTruthy()
  })
}
