import { expect } from 'vitest'

// 首条覆盖调试台的默认示例。通用页面填写完整 JSON，定制组件可指定关键字段。
export interface ExpectedPreview {
  expected: Record<string, unknown>
  visible: [string, ...string[]]
  absent?: string[]
}

export interface PreviewCase extends ExpectedPreview {
  text: string
  fields?: Record<string, unknown>
  stream?: ExpectedPreview
}

export const previewCases = new Map<string, [PreviewCase, ...PreviewCase[]]>()

export function casesFor(id: string) {
  const cases = previewCases.get(id)
  if (!cases?.length) throw new Error(`${id} 缺少页面验收样例，请更新 tests/previewCases.ts`)
  return cases
}

// 通用预览中字段值嵌在 JSON 行内，禁止内容也按片段匹配。
export function expectGenericPreview(text: string, view: ExpectedPreview, label: string) {
  for (const fragment of view.visible) expect(text, label).toContain(fragment)
  for (const fragment of view.absent ?? []) expect(text, label).not.toContain(fragment)
  expect(JSON.parse(text), label).toStrictEqual(view.expected)
}
