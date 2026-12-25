import { z } from 'zod'
import { isMoney } from '@/shared/utilities/money'
import Decimal from 'decimal.js'
export const transfer = z.object({
  dest: z
    .string()
    .min(6)
    .max(34)
    .regex(/^[0-9]+$/),
  amount: z.string().refine(isMoney),
  note: z.string().max(140),
})
export const decision = z.object({ rationale: z.string().trim().min(5).max(2000) })
export const setting = z.object({ value: z.string().regex(/^\d{1,16}(\.\d{1,4})?$/) })
export const roles = z.object({
  role: z.array(z.enum(['CUSTOMER', 'REVIEW_EMPLOYEE', 'SYSTEM_ADMIN'])).nonempty(),
})
export const ticket = (limit: string) =>
  z
    .object({
      type: z.enum(['RAISE_LIMIT', 'UPDATE_CONTACT', 'RELEASE_HELD']),
      desc: z.string().trim().min(5).max(2000),
      value: z.string().min(1),
      agree: z.boolean().refine((v) => v),
      file: z.custom<File>(
        (v) => v instanceof File && v.size > 0 && v.size <= 10 * 1024 * 1024 && /\.(wav|flac)$/i.test(v.name),
      ),
    })
    .refine(
      ({ type, value }) => {
        if (type === 'RAISE_LIMIT') return isMoney(value) && new Decimal(value).gt(limit)
        if (type === 'UPDATE_CONTACT') return /^(?:\+?[1-9][0-9]{7,14}|0[0-9]{8,14})$/.test(value)
        return z.string().uuid().safeParse(value).success
      },
      { path: ['value'] },
    )
