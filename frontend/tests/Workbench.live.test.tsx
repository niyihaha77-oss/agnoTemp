// @vitest-environment jsdom
import { cleanup, render, screen, within } from '@testing-library/react'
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

if (agents.length === 0) {
  it.runIf(port)('空清单显示接入指引，保留健康状态', async () => {
    await openWorkbench()
    expect(screen.getByRole('heading', { name: '尚未接入 Agent' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: /运行 Agent/ })).toBeNull()
  })
}

for (const agent of agents) {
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
    await user.click(screen.getByText('HTTP JSON'))
    await user.click(screen.getByRole('button', { name: /运行 Agent/ }))
    await output.findByText('已完成', { selector: '.succeeded' })
    await user.click(output.getByRole('tab', { name: 'JSON' }))
    expect(JSON.parse(panel.querySelector('pre')?.textContent ?? '')).toMatchObject(sample.expected)
  })
}
