import { z } from 'zod'

const nonEmpty = z.string().trim().min(1)
export const briefSchema = z.strictObject({
  title: nonEmpty,
  summary: nonEmpty,
  actions: z.array(nonEmpty),
})

export type Brief = z.infer<typeof briefSchema>
