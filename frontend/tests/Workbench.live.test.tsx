// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { App } from '../src/app/App'
import { kindNames } from '../src/features/catalog'
import { installLayoutMocks } from './dom'
import { localService, runWait } from './liveService'
import { casesFor, previewCases } from './previewCases'

const port = process.env.AGENT_TEST_PORT
afterEach(cleanup)

// 仅在显式指定本机端口时联调，只向免令牌的 local 服务发送样本。
async function openWorkbench() {
  const { base, entries } = await localService(port)
  const http = fetch
  installLayoutMocks()
  vi.stubGlobal('fetch', (path: string, init?: RequestInit) =>
    http(base + path, { ...init, redirect: 'error' }),
  )

  render(<App />)
  await screen.findByText(/本地模型/)
  if (entries.length) {
    const selector = within(screen.getByRole('radiogroup', { name: '选择入口' }))
    for (const { id, name } of entries) expect(selector.getByTitle(id).textContent).toBe(name)
  }
  return { entries, user: userEvent.setup() }
}

if (previewCases.size === 0) {
  it.runIf(port)('空清单显示接入指引，保留健康状态', async () => {
    await openWorkbench()
    expect(screen.getByRole('heading', { name: '尚未接入 Agent' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: /运行 Agent/ })).toBeNull()
  })
}

for (const id of previewCases.keys()) {
  it.runIf(port)(`通过真实代理运行 ${id} 的默认流式样例`, async () => {
    const [sample] = casesFor(id)
    const { user, entries } = await openWorkbench()
    const agent = entries.find((item) => item.id === id)
    if (!agent) throw new Error('未找到入口 ' + id)
    await user.click(within(screen.getByRole('radiogroup', { name: '选择入口' })).getByTitle(id))
    const input = screen.getByLabelText(agent.inputLabel)
    expect(input).toHaveProperty('value', agent.example)
    if (!agent.example) fireEvent.change(input, { target: { value: sample.text } })
    expect(input).toHaveProperty('value', sample.text)
    const submit = screen.getByRole('button', { name: '运行 ' + kindNames[agent.kind] })
    const fillFields = () => fireEvent.change(screen.getByLabelText('JSON 字段'), {
      target: { value: JSON.stringify(sample.fields) },
    })
    if (sample.fields && agent.protocol === 'events') fillFields()
    await user.click(submit)
    const panel = screen.getByRole('region', { name: '运行结果' })
    const output = within(panel)
    await output.findByText('已完成', { selector: '.succeeded' }, runWait)
    // 业务文案也可能是「已完成」，只在结果正文内匹配样例。
    const preview = panel.querySelector<HTMLElement>('.output-body')
    if (!preview) throw new Error('未找到结果预览')
    const result = within(preview)
    const stream = sample.stream ?? sample
    for (const text of stream.visible) {
      if (agent.example) expect(result.getAllByText(text).length).toBeGreaterThan(0)
      else expect(preview.textContent).toContain(text)
    }
    const lines = preview.querySelector('pre')?.textContent?.split(/\r?\n/).map((line) => line.trim())
    for (const text of stream.absent ?? []) {
      expect(result.queryByText(text)).toBeNull()
      if (lines) expect(lines).not.toContain(text)
    }
    await user.click(output.getByRole('tab', { name: 'JSON' }))
    expect(JSON.parse(panel.querySelector('pre')?.textContent ?? '')).toMatchObject(stream.expected)
    await user.click(output.getByRole('tab', { name: '事件流' }))
    expect(output.getByText('RUN_FINISHED')).toBeTruthy()
    await user.click(screen.getByText('HTTP JSON'))
    if (sample.fields) fillFields()
    await user.click(submit)
    await output.findByText('已完成', { selector: '.succeeded' }, runWait)
    await user.click(output.getByRole('tab', { name: 'JSON' }))
    expect(JSON.parse(panel.querySelector('pre')?.textContent ?? '')).toMatchObject(sample.expected)
  }, runWait && 5000 + 2 * runWait.timeout)
}
