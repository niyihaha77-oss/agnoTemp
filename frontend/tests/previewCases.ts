// 首条覆盖调试台的默认示例。预期字段和页面文案独立于业务代码，按可见的完整行比对。
export interface PreviewCase {
  text: string
  expected: Record<string, unknown>
  visible: [string, ...string[]]
  absent?: string[]
}

export const previewCases = new Map<string, [PreviewCase, ...PreviewCase[]]>([
  ['brief', [
    {
      text: '周五发布新版工作台，周四完成验收。\n待办：小李整理部署文档。\n待办：小周周四确认回归结果。',
      expected: { actions: ['小李整理部署文档', '小周周四确认回归结果'] },
      visible: ['周五发布新版工作台，周四完成验收', '小李整理部署文档', '小周周四确认回归结果'],
      absent: ['原文未列出行动项'],
    },
    {
      text: '会议结束。',
      expected: { title: '会议结束', actions: [] },
      visible: ['会议结束', '原文未列出行动项'],
      absent: ['小李整理部署文档', '小周周四确认回归结果'],
    },
  ]],
  ['triage', [
    {
      text: '全公司用户无法登录审批系统，提示验证码失效，影响今天的发版。',
      expected: { category: '账号访问', priority: 'P1', team: '身份与权限组' },
      visible: ['账号访问', 'P1 · 紧急', '身份与权限组'],
      absent: ['P3 · 常规'],
    },
    {
      text: '在哪里修改字号？',
      expected: { category: '使用咨询', priority: 'P3', team: '服务台' },
      visible: ['使用咨询', 'P3 · 常规', '服务台'],
      absent: ['P1 · 紧急'],
    },
  ]],
])

export function casesFor(id: string) {
  const cases = previewCases.get(id)
  if (!cases?.length) throw new Error(`${id} 缺少页面验收样例，请更新 tests/previewCases.ts`)
  return cases
}
