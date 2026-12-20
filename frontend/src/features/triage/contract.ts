import { z } from 'zod'

export const teams = {
  账号访问: '身份与权限组',
  支付结算: '财务系统组',
  系统故障: '平台运维组',
  使用咨询: '服务台',
} as const

const nonEmpty = z.string().trim().min(1)
export const triageSchema = z.strictObject({
  category: z.enum(['账号访问', '支付结算', '系统故障', '使用咨询']),
  priority: z.enum(['P1', 'P2', 'P3']),
  team: nonEmpty,
  summary: nonEmpty,
  next_steps: z.array(nonEmpty).min(1).max(3),
}).refine((value) => teams[value.category] === value.team)

export type Triage = z.infer<typeof triageSchema>
