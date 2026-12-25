import { test, expect, vi } from 'vitest'
import * as rules from '@/shared/validation/forms'
import * as identity from '@/shared/validation/identity'
import { digits, amountText, isMoney, remaining, fmtDate, fmtMoney } from '@/shared/utilities/money'
import { buildPath, createClient } from '@/shared/api/queries'
import { api, request, bindSession } from '@/shared/api/client'
import { translateError } from '@/shared/api/errors'
import i18n from '@/locales'
import ar from '@/locales/ar.json'
import en from '@/locales/en.json'
test.each([
  '0',
  '-1',
  '.1',
  '1.',
  '0.0001',
  '10000000000000000',
  '12.300',
  '1e4',
  '+1',
  '1,000',
  'NaN',
  ' Infinity ',
  '01.00 ',
])('rejects %s', (v) => expect(isMoney(v)).toBe(false))
test('money stays exact for subunits and large amounts', async () => {
  expect(remaining('0.30', '0.20')).toBe('0.10')
  expect(remaining('9999999999999999.99', '0.01')).toBe('9999999999999999.98')
  expect(remaining('0', '0.01')).toBe('-0.01')
  expect(amountText('9999999999999999.99')).toBe('9,999,999,999,999,999.99')
  expect(digits('۰۱۲٣٤٥٦٧٨٩٫٠١')).toBe('0123456789.01')
  expect(fmtMoney('1000')).toBe('1,000.00 ر.س')
  expect(fmtMoney(1, 'USD')).toBe('1.00 USD')
  expect(fmtDate(null)).toBe('—')
  expect(fmtDate('2025-06-01T00:00:00')).toBe(fmtDate('2025-06-01T00:00:00Z'))
  await i18n.changeLanguage('en')
  expect(fmtMoney(1)).toBe('1.00 SAR')
  expect(fmtDate('2025-06-01T20:00:00+03:00')).toMatch(/Jun/)
  expect(translateError('INVALID_OTP')).toMatch(/code/)
  expect(translateError()).toMatch(/request/)
  await i18n.changeLanguage('ar')
  expect(translateError('UNKNOWN', 'stack trace')).not.toContain('stack')
  expect(translateError('UNKNOWN', 'فشل')).toBe('فشل')
  expect(translateError('NETWORK')).toContain('تعذر')
})
test('locale keys match and both catalogs have translations', () => {
  expect(Object.keys(ar).sort()).toEqual(Object.keys(en).sort())
  expect(Object.values(ar).every(Boolean) && Object.values(en).every(Boolean)).toBe(true)
})
test('password, MFA, recovery and consent checks', () => {
  const user = {
    full_name: 'Sara',
    email: 'sara@example.org',
    password: 'Pass#123',
    confirm: 'Pass#123',
    agree: true,
  }
  expect(identity.register.safeParse(user).success).toBe(true)
  for (const change of [{ full_name: ' ' }, { agree: false }, { password: 'weak' }, { confirm: 'other' }])
    expect(identity.register.safeParse({ ...user, ...change }).success).toBe(false)
  expect(identity.login.parse({ ...user, totp: '١٢٣٤٥٦' }).totp).toBe('123456')
  expect(identity.login.safeParse({ ...user, totp: '123' }).success).toBe(false)
  expect(identity.mfa.safeParse(user).success).toBe(false)
  expect(identity.resetPassword.safeParse({ token: 's'.repeat(54), new_password: 'Test#123' }).success).toBe(
    true,
  )
  expect(rules.roles.safeParse({ role: [] }).success).toBe(false)
  expect(rules.decision.safeParse({ rationale: '    ' }).success).toBe(false)
})
test('monetary forms validate limits and identifiers', () => {
  const t = { amount: '0.01', dest: '0001234567', note: '' }
  expect(rules.transfer.parse(t).dest).toBe(t.dest)
  for (const change of [{ amount: '0.001' }, { dest: 'abc123' }, { note: 'x'.repeat(141) }])
    expect(rules.transfer.safeParse({ ...t, ...change }).success).toBe(false)
  const data = {
    type: 'RAISE_LIMIT',
    desc: 'long enough',
    agree: true,
    file: new File(['wave'], 'clip.wav'),
    value: '99.01',
  }
  const valid = (fields: object) => rules.ticket('99').safeParse({ ...data, ...fields }).success
  expect(valid({})).toBe(true)
  for (const change of [
    { value: '99' },
    { value: 'abc' },
    { file: null },
    { file: new File([], 'empty.wav') },
    { file: new File(['x'], 'x.exe') },
    { file: new File([new ArrayBuffer(10485761)], 'big.flac') },
    { agree: false },
  ])
    expect(valid(change)).toBe(false)
  expect(valid({ type: 'UPDATE_CONTACT', value: '+966500000000' })).toBe(true)
  expect(valid({ type: 'RELEASE_HELD', value: crypto.randomUUID() })).toBe(true)
})
test('paths are encoded and reads deduplicated until invalidation', async () => {
  expect(buildPath('/test/{id}', { id: '1/2' }, new URLSearchParams({ q: 'x y' }))).toBe('/test/1%2F2?q=x+y')
  const client = createClient()
  const queryFn = vi.fn(async () => 5)
  const read = () => client.fetchQuery({ queryKey: ['accounts'], queryFn })
  await Promise.all([read(), read()])
  expect(queryFn).toHaveBeenCalledTimes(1)
  await client.invalidateQueries({ queryKey: ['accounts'] })
  await read()
  expect(queryFn).toHaveBeenCalledTimes(2)
  client.clear()
  expect(client.getQueryData(['accounts'])).toBeUndefined()
})
test('refresh rotation is shared by concurrent reads and never repeats failed payments', async () => {
  document.cookie = 'sada_csrf=test;path=/'
  const expired = async () => Response.json({ code: 'UNAUTHORIZED' }, { status: 401 })
  const send = vi
    .fn()
    .mockImplementationOnce(expired)
    .mockImplementationOnce(expired)
    .mockResolvedValueOnce(new Response())
    .mockImplementation(() => Response.json({ ok: true }))
  vi.stubGlobal('fetch', send)
  try {
    const results = await Promise.all([api('/accounts'), api('/tickets')])
    expect(results[0].data).toEqual({ ok: true })
    expect(send.mock.calls.filter(([p]) => p.endsWith('/refresh'))).toHaveLength(1)
    expect(send.mock.calls[0][1].headers.get('X-CSRF-Token')).toBe('test')
    send.mockResolvedValueOnce(new Response('bad', { status: 502 }))
    await expect(api('/transfers', { method: 'POST', body: '{}' })).rejects.toMatchObject({ code: 'NETWORK' })
    expect(send).toHaveBeenCalledTimes(6)
    send.mockImplementationOnce(expired).mockImplementationOnce(expired)
    const ended = vi.fn()
    window.addEventListener('session-expired', ended, { once: true })
    expect((await request('/accounts')).status).toBe(401)
    expect(ended).toHaveBeenCalledOnce()
  } finally {
    document.cookie = 'sada_csrf=;max-age=0;path=/'
    vi.unstubAllGlobals()
  }
})

test('a changed session cookie blocks a stale write before fetch', async () => {
  document.cookie = 'sada_csrf=old;path=/'
  bindSession('old')
  document.cookie = 'sada_csrf=other;path=/'
  const send = vi.fn()
  vi.stubGlobal('fetch', send)
  try {
    await expect(request('/transfers', { method: 'POST' })).rejects.toMatchObject({ name: 'AbortError' })
    expect(send).not.toHaveBeenCalled()
  } finally {
    bindSession()
    document.cookie = 'sada_csrf=;max-age=0;path=/'
    vi.unstubAllGlobals()
  }
})
