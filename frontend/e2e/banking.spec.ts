import { test, expect, type Page } from '@playwright/test'

const customer = ['ahmad.mansouri@example.com', 'Customer#2026'] as const
const reviewer = ['maryam.review@sada.example', 'Reviewer#2026'] as const
const admin = ['abdullah.admin@sada.example', 'Admin#2026'] as const
async function login(page: Page, email: string, password: string) {
  await page.goto('/login')
  await page.locator('[type=email]').fill(email)
  await page.locator('[type=password]').fill(password)
  await page.getByRole('button', { name: 'تسجيل الدخول' }).click()
  await expect(page.locator('header')).toBeVisible({ timeout: 20000 })
}
async function logout(page: Page) {
  await page.getByText('خروج', { exact: true }).click()
  await expect(page).toHaveURL(/login$/)
}
async function fits(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
}
async function pay(page: Page, amount: string, retry = false) {
  await page.goto('/transfers/new')
  await page.getByLabel('رقم المستفيد').fill('100058329017')
  await page.getByLabel('مبلغ التحويل').fill(amount)
  await page.getByText('متابعة للتحقق').click()
  const code = await page.locator('.warn strong.mono').innerText()
  await fits(page)
  async function enter(value: string) {
    for (let i = 0; i < 6; i++) await page.locator('.otp input').nth(i).fill(value[i])
    await page.getByRole('button', { name: /تأكيد التحويل/ }).click()
  }
  if (retry) {
    await enter(code === '000000' ? '111111' : '000000')
    await expect(page.locator('.error')).toContainText('رمز التحقق')
  }
  await enter(code)
  return page.locator('.result .ref').innerText()
}
test('mobile transfer, incorrect OTP, claim, settlement and notification', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await login(page, ...customer)
  await expect(page.locator('table')).toBeVisible()
  await fits(page)
  await page.goto('/admin/settings')
  await expect(page).toHaveURL(/\/$/)
  const ref = await pay(page, '5000', true)
  await expect(page.locator('.chip.HELD')).toBeVisible()
  await fits(page)
  await logout(page)
  await login(page, ...reviewer)
  await page.getByRole('row').filter({ hasText: ref }).getByRole('link').click()
  await page.getByText('استلام الحالة', { exact: true }).click()
  await page.locator('textarea').fill('تم التحقق مع العميل')
  await page.getByText('قبول', { exact: true }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'تأكيد', exact: true }).click()
  await expect(page.getByRole('row').filter({ hasText: ref })).toContainText('ACCEPTED')
  await logout(page)
  await login(page, ...customer)
  await page.getByText('الإشعارات', { exact: true }).click()
  const events = page.locator('.update').filter({ hasText: ref })
  await expect(events).toHaveCount(2)
  await expect(events.first()).toContainText('COMPLETED')
  await expect(events.last()).toContainText('HELD')
})
test('record mono PCM, submit while AI is offline, listen, approve and check account', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, ...customer)
  await page.goto('/support/new')
  await page.getByLabel('الحد اليومي المطلوب بالريال').fill('30000')
  await page.getByLabel('وصف الطلب').fill('طلب رفع الحد اليومي')
  await page.getByText('بدء التسجيل').click()
  const stop = page.getByRole('button', { name: /إيقاف التسجيل/ })
  await expect(stop).toBeEnabled({ timeout: 18000 })
  await page.waitForTimeout(500)
  await stop.click()
  const audio = page.locator('audio')
  await expect(audio).toBeVisible()
  await fits(page)
  const info = await audio.evaluate(async (el) => {
    const view = new DataView(await (await fetch((el as HTMLAudioElement).src)).arrayBuffer())
    return [
      view.getUint16(20, true),
      view.getUint16(22, true),
      view.getUint32(24, true),
      view.getUint16(34, true),
      view.getUint32(40, true) / 32000,
    ]
  })
  expect(info.slice(0, 4)).toEqual([1, 1, 16000, 16])
  expect(info[4]).toBeGreaterThanOrEqual(10)
  expect(info[4]).toBeLessThanOrEqual(60)
  await page.getByRole('checkbox').check()
  await page.getByText('إرسال الطلب بأمان').click()
  const ref = await page.locator('.result .ref').innerText()
  await logout(page)
  await login(page, ...reviewer)
  await page.locator('.update').filter({ hasText: ref }).getByRole('button').click()
  await page.getByRole('button', { name: /استماع/ }).click()
  await expect(page.locator('audio')).toBeVisible()
  await page.locator('textarea').fill('تم التحقق من التفاصيل')
  await page.getByText('قبول', { exact: true }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'تأكيد', exact: true }).click()
  await expect(page.getByRole('row').filter({ hasText: ref })).toContainText('ACCEPTED')
  await logout(page)
  await login(page, ...customer)
  await expect(page.locator('.grid-4')).toContainText('30,000')
})
test('microphone permission failure leaves upload available', async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      throw new DOMException('denied', 'NotAllowedError')
    }
  })
  await login(page, ...customer)
  await page.goto('/profile')
  await page.getByText('طلب تحديث بيانات التواصل').click()
  await page.getByText('بدء التسجيل').click()
  await expect(page.getByRole('alert')).toContainText('الميكروفون')
  await expect(page.getByLabel('رفع تسجيل')).toBeEnabled()
})
test('administrator settings, users, audit filters, ledger reversal and model exports', async ({ page }) => {
  await login(page, ...customer)
  const ref = await pay(page, '25')
  await logout(page)
  await login(page, ...admin)
  await page.getByRole('link', { name: 'الإدارة' }).click()
  const form = page.locator('form').filter({ hasText: 'عتبة المراجعة الصوتية' })
  await form.locator('input').fill('0.6')
  await form.getByRole('button').click()
  await page.getByRole('dialog').getByRole('button', { name: 'تأكيد', exact: true }).click()
  await expect(page.getByText(/تم الحفظ/)).toBeVisible()
  await page.getByText('المستخدمون والصلاحيات').click()
  await expect(page.getByText(customer[0])).toBeVisible()
  await page.getByText('سجل التدقيق', { exact: true }).click()
  await page.locator('select').selectOption('UPDATE_SETTING')
  await expect(page.locator('tbody')).toContainText('UPDATE_SETTING')
  await page.getByText('دفتر الأستاذ', { exact: true }).click()
  await page.getByRole('row').filter({ hasText: '25.00' }).getByRole('button').click()
  await page.getByRole('dialog').getByRole('button', { name: 'تأكيد', exact: true }).click()
  await expect(page.getByText('تم العكس')).toBeVisible()
  await page.getByText('تقييم النماذج', { exact: true }).click()
  await expect(page.locator('tbody')).toContainText('12.50%')
  for (const format of ['CSV', 'JSON']) {
    const downloaded = page.waitForEvent('download')
    await page.getByText('تنزيل ' + format).click()
    expect((await downloaded).suggestedFilename()).toBe('sada-models.' + format.toLowerCase())
  }
  await logout(page)
  await login(page, ...customer)
  await expect(page.getByRole('row').filter({ hasText: ref })).toContainText('REVERSED')
  await page.goto('/statements')
  await expect(page.getByRole('row').filter({ hasText: ref })).toHaveCount(2)
})

test('customer and reviewer keep a WebRTC call connected while scoring is offline', async ({
  page,
  browser,
}) => {
  const agent = await browser.newPage()
  try {
    await login(page, ...customer)
    await login(agent, ...reviewer)
    for (const p of [page, agent]) await p.getByRole('link', { name: 'الدعم المباشر' }).click()
    await page.getByRole('checkbox').check()
    await page.getByText('اتصال بالدعم', { exact: true }).click()
    await agent.getByText('رد على المكالمة').click()
    await expect(agent.getByText('المكالمة متصلة')).toBeVisible({ timeout: 16000 })
    await expect(page.getByText('المكالمة متصلة')).toBeVisible()
    await expect(agent.getByText(/التقييم غير متاح/)).toBeVisible({ timeout: 17000 })
    expect(
      await agent
        .locator('audio')
        .evaluate(
          (el) => ((el as HTMLAudioElement).srcObject as MediaStream)?.getAudioTracks()[0].readyState,
        ),
    ).toBe('live')
    await agent.getByText('إنهاء المكالمة').click()
    await expect(page.getByText('انتهت المكالمة')).toBeVisible()
  } finally {
    await agent.close()
  }
})

test('registration, password reauthentication and session rotation', async ({ page }) => {
  const email = 'sada-browser@example.com'
  await page.goto('/register')
  await page.locator('form input').first().fill('اختبار المستخدم')
  await page.locator('[type=email]').fill(email)
  await page.locator('[name=password]').fill('DemoPass#123')
  await page.locator('[name=confirm]').fill('DemoPass#123')
  await page.getByRole('checkbox').check()
  await page.getByRole('button', { name: 'إنشاء حساب شخصي' }).click()
  await page.getByRole('link', { name: 'ملفي' }).click()
  await page.locator('[name=current_password]').fill('wrong')
  await page.locator('[name=new_password]').fill('NewPass#123')
  await page.getByRole('button', { name: 'تغيير كلمة المرور' }).click()
  await expect(page.getByRole('alert')).toContainText('غير صحيحة')
  await page.locator('[name=current_password]').fill('DemoPass#123')
  await page.getByRole('button', { name: 'تغيير كلمة المرور' }).click()
  await expect(page).toHaveURL(/login$/)
  await login(page, email, 'NewPass#123')
  await expect(page.locator('.grid-4')).toContainText('10,000')
})

test('browser rotates HTTP-only credentials and recovers a lost payment response', async ({ page }) => {
  await login(page, ...customer)
  const context = page.context()
  const cookies = await context.cookies()
  const refresh = cookies.find((c) => c.name === 'sada_refresh')
  expect(refresh?.httpOnly).toBe(true)
  expect(cookies.find((c) => c.name === 'sada_access')?.httpOnly).toBe(true)
  expect(await page.evaluate(() => localStorage.getItem('sada.token'))).toBeNull()
  await context.clearCookies({ name: 'sada_access' })
  await page.goto('/profile')
  await expect(page.locator('header')).toBeVisible()
  const rotated = (await context.cookies()).find((c) => c.name === 'sada_refresh')
  expect(rotated?.httpOnly).toBe(true)
  expect(rotated?.value).not.toBe(refresh?.value)
  const keys: string[] = []
  const refs: string[] = []
  await page.route('**/api/v1/transfers', async (route) => {
    keys.push(route.request().headers()['idempotency-key'])
    const response = await route.fetch()
    refs.push((await response.json()).reference)
    if (keys.length === 1) await route.abort('failed')
    else await route.fulfill({ response })
  })
  await page.goto('/transfers/new')
  await page.getByLabel('رقم المستفيد').fill('100058329017')
  await page.getByLabel('مبلغ التحويل').fill('27')
  await page.getByText('متابعة للتحقق').click()
  const code = await page.locator('.warn strong.mono').innerText()
  for (let i = 0; i < 6; i++) await page.locator('.otp input').nth(i).fill(code[i])
  const confirm = page.getByRole('button', { name: /تأكيد التحويل/ })
  await confirm.click()
  await expect(page.locator('.error')).toContainText('تعذر تأكيد النتيجة')
  await confirm.click()
  await expect(page.locator('.result .ref')).toHaveText(refs[0])
  expect(keys[0]).toBeTruthy()
  expect(keys).toEqual([keys[0], keys[0]])
  expect(refs).toEqual([refs[0], refs[0]])
  await page.getByText('تفاصيل التحويل').click()
  await expect(page.getByRole('heading', { name: refs[0] })).toBeVisible()
  await page.goto('/transfers')
  await page.getByLabel('الاتجاه').selectOption('outgoing')
  await expect(page.getByRole('link', { name: refs[0] })).toHaveCount(1)
  await logout(page)
  expect((await context.cookies()).filter((c) => c.name.startsWith('sada_'))).toHaveLength(0)
})
