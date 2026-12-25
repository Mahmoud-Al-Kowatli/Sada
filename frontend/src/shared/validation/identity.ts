import { z } from 'zod'
import { digits } from '@/shared/utilities/digits'
export const password = z
  .string()
  .min(8)
  .max(128)
  .regex(/\p{N}/u)
  .regex(/[^\p{L}\p{N}]/u)
const email = z.string().trim().email()
const current = z.string().min(1).max(128)
export const factor = z
  .string()
  .transform(digits)
  .pipe(z.string().regex(/^\d{6}$/))
export const verification = z.object({ code: z.array(z.string().regex(/^\d$/)).length(6) })
const optionalFactor = z.union([factor, z.literal('')]).optional()
export const login = z.object({ email, password: current, totp: optionalFactor })
export const register = z
  .object({
    full_name: z.string().trim().min(3).max(120),
    email,
    password,
    confirm: z.string(),
    agree: z.boolean().refine((v) => v),
  })
  .refine((v) => v.password === v.confirm, { path: ['confirm'] })
export const changePassword = z.object({ current_password: current, new_password: password })
export const reauth = z.object({ password: current, totp: optionalFactor })
export const mfa = z.object({ password: current, totp: factor })
export const forgot = z.object({ email })
export const proof = z.object({ token: z.string().trim().min(32).max(128) })
export const resetPassword = proof.extend({ new_password: password, totp: optionalFactor })
