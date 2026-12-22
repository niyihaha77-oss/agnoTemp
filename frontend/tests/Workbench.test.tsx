// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { installLayoutMocks } from './dom'
import { App } from '../src/app/App'
import { agents } from '../src/features/agents'
import { probe } from './probe'

vi.mock('../src/features/agents', () => ({ agents: [] }))

const payload = { value: '返回内容' }
const health = { status: 'ok', profile: 'dev', provider: 'local', auth_required: false }

function agui() {
  const events = [
    { type: 'RUN_STARTED' },
    { type: 'TEXT_MESSAGE_CONTENT', delta: JSON.stringify(payload) },
    { type: 'RUN_FINISHED' },
  ]
  return new Response(events.map((event) => 'data: ' + JSON.stringify(event) + '\n\n').join(''), {
    headers: { 'Content-Type': 'text/event-stream', 'X-Correlation-ID': 'it-test-123' },
  })
}

const request = vi.fn<typeof fetch>()

beforeEach(() => {
  agents.splice(0, agents.length, probe('alpha'), probe('beta'))
  request.mockReset()
  vi.stubGlobal('fetch', request)
  installLayoutMocks()
})
afterEach(cleanup)

async function setup() {
  const user = userEvent.setup()
  render(<App />)
  await screen.findByText(/开发环境/)
  return user
}

describe('Agent 调试台', () => {
  it('将兼容接口标识为 OpenAI 兼容', async () => {
    request.mockResolvedValueOnce(Response.json({ ...health, provider: 'openai' }))
    await setup()
    expect(screen.getByText('开发环境 · OpenAI 兼容')).toBeTruthy()
    expect(request).toHaveBeenCalledTimes(1)
  })

  it('空项目只检查服务状态并提示接入，不发起运行请求', async () => {
    agents.length = 0
    request.mockResolvedValueOnce(Response.json(health))
    await setup()
    expect(screen.getByRole('heading', { name: '尚未接入 Agent' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: /运行 Agent/ })).toBeNull()
    expect(screen.queryByRole('textbox')).toBeNull()
    expect(request.mock.calls.map(([url]) => url)).toEqual(['/api/health'])
  })

  it('从 AG-UI 展示结构化输出，可查看 JSON、请求 ID 和事件序列', async () => {
    request.mockResolvedValueOnce(Response.json(health)).mockResolvedValueOnce(agui())
    const user = await setup()
    await user.click(screen.getByRole('button', { name: /运行 Agent/ }))
    await screen.findByText('返回内容')
    expect(screen.getByText('已完成')).toBeTruthy()
    expect(screen.getByText(/ID it-test-/)).toBeTruthy()
    expect(request.mock.calls[1]?.[0]).toBe('/api/alpha/agui')
    await user.click(screen.getByRole('tab', { name: 'JSON' }))
    expect(screen.getByText(/"value"/).textContent).toContain('返回内容')
    await user.click(screen.getByRole('tab', { name: '事件流' }))
    expect(screen.getByText('RUN_FINISHED')).toBeTruthy()
  })

  it('内网 HTTP 缺少 randomUUID 时，两种调用都生成独立的请求 ID', async () => {
    vi.stubGlobal('crypto', { getRandomValues: crypto.getRandomValues.bind(crypto) })
    request.mockResolvedValueOnce(Response.json(health)).mockResolvedValueOnce(agui())
      .mockResolvedValueOnce(Response.json(payload))
    const user = await setup()
    const button = screen.getByRole('button', { name: /运行 Agent/ })
    await user.click(button)
    await screen.findByText('已完成')
    const stream = request.mock.calls[1]?.[1]
    const id = new Headers(stream?.headers).get('X-Correlation-ID')
    expect(id).toMatch(/^[a-zA-Z0-9._-]{1,64}$/)
    expect(JSON.parse(String(stream?.body))).toMatchObject({ runId: id, threadId: 'thread-' + id })
    await user.click(screen.getByText('HTTP JSON'))
    await user.click(button)
    await screen.findByText('已完成')
    const next = new Headers(request.mock.calls[2]?.[1]?.headers).get('X-Correlation-ID')
    expect(next).toMatch(/^[a-zA-Z0-9._-]{1,64}$/)
    expect(next).not.toBe(id)
  })

  it('浏览器无法生成请求 ID 时提示更换浏览器或使用 HTTPS，且不发送正文', async () => {
    vi.stubGlobal('crypto', undefined)
    request.mockResolvedValueOnce(Response.json(health))
    const user = await setup()
    await user.click(screen.getByRole('button', { name: /运行 Agent/ }))
    await screen.findByText(/无法生成请求 ID.*HTTPS/)
    expect(request.mock.calls.map(([url]) => url)).toEqual(['/api/health'])
  })

  it('分开保存两个草稿，beta支持快捷键和 JSON 模式', async () => {
    request.mockResolvedValueOnce(Response.json(health)).mockResolvedValueOnce(
      Response.json({ value: '返回内容乙' }),
    )
    const user = await setup()
    const source = screen.getByLabelText('alpha 输入')
    fireEvent.change(source, { target: { value: '第一段输入' } })
    await user.click(screen.getByText('beta'))
    await user.click(screen.getByText('HTTP JSON'))
    const notes = screen.getByLabelText('beta 输入')
    fireEvent.change(notes, { target: { value: '第二段输入' } })
    fireEvent.keyDown(notes, { key: 'Enter', ctrlKey: true })
    await screen.findByText('返回内容乙')
    expect(request.mock.calls[1]?.[0]).toBe('/api/beta')
    expect(JSON.parse(String(request.mock.calls[1]?.[1]?.body))).toEqual({ text: '第二段输入' })
    await user.click(screen.getByText('alpha'))
    expect((screen.getByLabelText('alpha 输入') as HTMLTextAreaElement).value).toBe('第一段输入')
    expect(screen.queryByText('返回内容乙')).toBeNull()
  })

  it('ID 与对象原型属性同名时仍能读写独立草稿', async () => {
    request.mockResolvedValueOnce(Response.json(health))
    // 隔离额外业务包，真实项目也可能已经注册 constructor。
    const others = agents.splice(1, agents.length - 1, probe('constructor'))
    try {
      const user = await setup()
      await user.click(screen.getByText('constructor'))
      expect(screen.getByDisplayValue('初始内容')).toBeTruthy()
      fireEvent.change(screen.getByLabelText('constructor 输入'), { target: { value: '独立草稿' } })
      await user.click(screen.getByText('alpha'))
      expect(screen.queryByDisplayValue('独立草稿')).toBeNull()
      await user.click(screen.getByText('constructor'))
      expect(screen.getByDisplayValue('独立草稿')).toBeTruthy()
    } finally {
      agents.splice(1, 1, ...others)
    }
  })

  it('只在请求头携带服务令牌，401 不展示上游错误正文', async () => {
    request.mockResolvedValueOnce(Response.json({ ...health, auth_required: true }))
      .mockResolvedValueOnce(new Response('provider-secret', { status: 401 }))
    const user = await setup()
    const button = screen.getByRole('button', { name: /运行 Agent/ }) as HTMLButtonElement
    expect(button.disabled).toBe(true)
    fireEvent.change(screen.getByLabelText('服务令牌'), { target: { value: 'test-token' } })
    await user.click(button)
    await screen.findByText(/访问令牌无效/)
    const options = request.mock.calls[1]?.[1]
    expect(new Headers(options?.headers).get('Authorization')).toBe('Bearer test-token')
    expect(String(options?.body)).not.toContain('test-token')
    expect(document.body.textContent).not.toContain('provider-secret')
    expect(screen.queryByText('API 文档')).toBeNull()
  })

  it('按去掉两端空白后的 Unicode 字符计数，提交时保留正文和原始草稿', async () => {
    request.mockResolvedValueOnce(Response.json(health)).mockResolvedValueOnce(Response.json(payload))
    const user = await setup()
    await user.click(screen.getByText('HTTP JSON'))
    const source = screen.getByLabelText('alpha 输入') as HTMLTextAreaElement
    const button = screen.getByRole('button', { name: /运行 Agent/ }) as HTMLButtonElement
    const body = '🚀\n' + '工'.repeat(5998)
    const draft = '\u3000\t' + body + '\n\u0085'
    fireEvent.change(source, { target: { value: draft } })
    expect(screen.getByText('6000 / 6000')).toBeTruthy()
    expect(button.disabled).toBe(false)
    await user.click(button)
    await screen.findByText('已完成')
    expect(JSON.parse(String(request.mock.calls[1]?.[1]?.body))).toEqual({ text: body })
    expect(source.value).toBe(draft)
    fireEvent.change(source, { target: { value: body + '多\n' } })
    expect(screen.getByText('6001 / 6000')).toBeTruthy()
    expect(button.disabled).toBe(true)
  })

  it('空内容和超长内容不提交，停止后忽略迟到的响应', async () => {
    let finish!: (value: Response) => void
    request.mockResolvedValueOnce(Response.json(health)).mockReturnValueOnce(
      new Promise<Response>((resolve) => { finish = resolve }),
    )
    const user = await setup()
    const source = screen.getByLabelText('alpha 输入')
    const button = screen.getByRole('button', { name: /运行 Agent/ }) as HTMLButtonElement
    for (const value of ['   ', '工'.repeat(6001)]) {
      fireEvent.change(source, { target: { value } })
      expect(button.disabled).toBe(true)
    }
    await user.click(screen.getByText('填入示例'))
    await user.click(button)
    await user.click(screen.getByRole('button', { name: /停止运行/ }))
    expect(request.mock.calls[1]?.[1]?.signal?.aborted).toBe(true)
    finish(agui())
    await waitFor(() => expect(screen.getByText(/已停止接收响应/)).toBeTruthy())
    expect(screen.queryByText('返回内容')).toBeNull()
  })

  it('服务离线时可重新连接，错误格式不能显示为成功', async () => {
    request.mockRejectedValueOnce(new TypeError('offline'))
      .mockResolvedValueOnce(Response.json(health))
      .mockResolvedValueOnce(Response.json({ unexpected: true }))
    const user = userEvent.setup()
    render(<App />)
    await user.click(await screen.findByRole('button', { name: /重新连接/ }))
    await screen.findByText(/开发环境/)
    await user.click(screen.getByText('HTTP JSON'))
    await user.click(screen.getByRole('button', { name: /运行 Agent/ }))
    await screen.findByText(/响应字段不符合约定/)
    expect(screen.queryByText('已完成')).toBeNull()
  })
})
