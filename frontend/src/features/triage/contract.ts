import { z } from 'zod'
import type { TriageCategory } from '../../../vite.config'

declare const __TRIAGE_TEAMS__: Readonly<Record<TriageCategory, string>>
export const teams = __TRIAGE_TEAMS__

const nonEmpty = z.string().trim().min(1)
export const triageSchema = z.strictObject({
  category: z.enum(Object.keys(teams) as TriageCategory[]),
  priority: z.enum(['P1', 'P2', 'P3']),
  team: nonEmpty,
  summary: nonEmpty,
  next_steps: z.array(nonEmpty).min(1).max(3),
}).refine((value) => teams[value.category] === value.team)

export type Triage = z.infer<typeof triageSchema>
