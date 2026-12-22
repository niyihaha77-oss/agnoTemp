import { chromium, type Page } from 'playwright-core'
import { expect, it } from 'vitest'
import { agents } from '../src/features/agents'
import type { AgentFeature } from '../src/features/defineAgent'
import { localService } from './liveService'
import { casesFor, type PreviewCase } from './previewCases'

const port = process.env.AGENT_TEST_PORT

async function openBrowser() {
  const failures: unknown[] = []
  for (const channel of [undefined, 'chrome', 'msedge']) {
    try {
      return await chromium.launch({ channel, headless: true })
    } catch (error) {
      failures.push(error)
    }
  }
  throw new AggregateError(failures,
    '无法启动 Chromium、Chrome 或 Edge，请在 frontend/ 执行 npx playwright-core install chromium')
}

async function runCase(page: Page, base: string, agent: AgentFeature, sample: PreviewCase) {
  const input = page.getByLabel(agent.inputLabel, { exact: true })
  await input.fill('  ' + sample.text + '\n')
  const output = page.getByRole('region', { name: '运行结果' })
  let expected: unknown
  for (const mode of ['json', 'stream'] as const) {
    await page.getByText(mode === 'json' ? 'HTTP JSON' : 'AG-UI 流式', { exact: true }).click()
    const [response] = await Promise.all([
      page.waitForResponse((reply) => reply.request().method() === 'POST'
        && reply.url() === base + agent.endpoints[mode]),
      page.getByRole('button', { name: /运行 Agent/ }).click(),
    ])
    const label = `${agent.id} · ${mode} · ${sample.text}`
    expect(response.status(), label).toBe(200)
    const body = response.request().postDataJSON()
    expect(mode === 'json' ? body.text : body.messages[0].content, label).toBe(sample.text)
    if (mode === 'json') {
      expected = JSON.parse(agent.decode(await response.json()).json)
      expect(expected, label).toMatchObject(sample.expected)
    }
    await output.locator('.run-meta').getByText('已完成', { exact: true }).waitFor()
    await output.getByRole('tab', { name: '结果预览', selected: true }).waitFor()
    const preview = (await output.locator('.output-body').innerText()).trim()
    expect(preview, label).not.toBe('')
    const lines = preview.split(/\r?\n/).map((line) => line.trim())
    for (const text of sample.visible) expect(lines, label).toContain(text)
    for (const text of sample.absent ?? []) expect(lines, label).not.toContain(text)
    await output.getByRole('tab', { name: 'JSON', exact: true }).click()
    expect(JSON.parse(await output.locator('pre').innerText()), label).toEqual(expected)
    if (mode === 'stream') {
      await output.getByRole('tab', { name: '事件流' }).click()
      await output.getByText('RUN_FINISHED', { exact: true }).waitFor()
    }
  }
}

it.runIf(port)('从部署页面逐个运行 Agent 并核对 HTTP 与 AG-UI 展示结果', async () => {
  const base = await localService(port)
  const browser = await openBrowser()
  try {
    const page = await browser.newPage({ serviceWorkers: 'block' })
    page.setDefaultTimeout(5000)
    const errors: Error[] = []
    page.on('pageerror', (error) => errors.push(error))
    await page.route('**/*', (route) =>
      new URL(route.request().url()).origin === base ? route.continue() : route.abort())
    const entry = await page.goto(base + '/home/index.html')
    expect(entry?.ok()).toBe(true)
    await page.getByText(/本地模型/).waitFor()
    expect(await page.locator('.agent-switch input[type=radio]').count()).toBe(agents.length)
    if (!agents.length) {
      await page.getByRole('heading', { name: '尚未接入 Agent' }).waitFor()
      expect(await page.getByRole('button', { name: /运行 Agent/ }).count()).toBe(0)
      expect(await page.getByRole('textbox').count()).toBe(0)
    }
    const viewport = page.viewportSize()
    for (const width of [320, 390]) {
      await page.setViewportSize({ width, height: 844 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    }
    if (viewport) await page.setViewportSize(viewport)
    for (const agent of agents) {
      const cases = casesFor(agent.id)
      await page.locator('.agent-switch').getByText(agent.name, { exact: true }).click()
      const input = page.getByLabel(agent.inputLabel, { exact: true })
      expect(await input.inputValue()).toBe(agent.example)
      expect(cases[0].text, agent.id).toBe(agent.example)
      for (const sample of cases) await runCase(page, base, agent, sample)
    }
    expect(errors).toEqual([])
  } finally {
    await browser.close()
  }
}, 30000)
