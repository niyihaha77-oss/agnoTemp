// 首条覆盖调试台的默认示例。预期字段和页面文案独立于业务代码，按可见的完整行比对。
interface ExpectedPreview {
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
