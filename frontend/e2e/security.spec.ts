import { test, expect, type Page } from '@playwright/test'
import { execFileSync } from 'node:child_process'
const email = 'khaled.salem@example.com',
  pass = 'Customer#2026'
async function signin(page: Page, account = email, password = pass) {
  await page.goto('/login')
  await page.locator('[name=email]').fill(account)
  await page.locator('[name=password]').fill(password)
  await page.locator('form button').click()
  await expect(page.locator('header')).toBeVisible()
}
test('logout reaches other tabs, customer switching clears the previous balance, expiry redirects', async ({
  page,
  context,
}) => {
  await signin(page)
  const tab = await context.newPage()
  await tab.goto('/')
  await expect(tab.locator('.grid-4')).toContainText('1000 7123 4455')
  await page.getByText('خروج', { exact: true }).click()
  await expect(tab).toHaveURL(/login$/)
  await signin(tab, 'noura.otaibi@example.com')
  await expect(tab.locator('.grid-4')).toContainText('1000 5832 9017')
  await expect(tab.locator('main')).not.toContainText('1000 7123 4455')
  await context.clearCookies({ name: /sada_(access|refresh)/ })
  await tab.getByRole('link', { name: 'ملفي' }).click()
  await expect(tab).toHaveURL(/login$/)
  await expect(tab.getByRole('alert')).toContainText('انتهت الجلسة')
})
test('incorrect password, recovery through local test mail, MFA enrollment and login', async ({
  page,
  request,
}) => {
  const user = 'browser-mfa@example.com'
  await page.goto('/register')
  for (const [name, value] of Object.entries({
    email: user,
    full_name: 'Browser User',
    password: pass,
    confirm: pass,
  }))
    await page.locator('[name=' + name + ']').fill(value)
  await page.getByRole('checkbox').check()
  await page.locator('form button').click()
  await page.getByText('خروج', { exact: true }).click()
  await page.locator('[name=email]').fill(user)
  await page.locator('[name=password]').fill('incorrect')
  await page.locator('form button').click()
  await expect(page.getByRole('alert')).toContainText('غير صحيحة')
  await page.locator('[href="/recover"]').click()
  await expect(page.getByRole('heading', { name: 'استعادة كلمة المرور' })).toBeVisible()
  await page.locator('[name=email]').fill(user)
  await page.locator('form button').first().click()
  await expect(page.getByRole('status')).toContainText('15')
  const response = await request.get('http://127.0.0.1:58062/test-mail', { params: { recipient: user } })
  await page.locator('[name=token]').fill(await response.json())
  const changed = 'Changed#2026'
  await page.locator('[name=new_password]').fill(changed)
  await page.locator('form button').last().click()
  await expect(page.getByRole('status')).toContainText('تم تحديث')
  await signin(page, user, changed)
  await page.locator('nav a[href="/profile"]').click()
  const mfa = page.locator('details').filter({ hasText: 'تطبيق المصادقة' }).first()
  await mfa.locator('summary').click()
  await mfa.locator('[name=password]').fill(changed)
  await mfa.locator('button').click()
  const key = await mfa.locator('bdi').innerText()
  function code(offset: number) {
    return execFileSync(
      process.platform === 'win32' ? '../backend/.venv/Scripts/python.exe' : '../backend/.venv/bin/python',
      [
        '-c',
        'import sys,pyotp,time;print(pyotp.TOTP(sys.stdin.read()).at(time.time()+int(sys.argv[1])))',
        String(offset),
      ],
      { input: key, encoding: 'utf8' },
    ).trim()
  }
  await mfa.locator('[name=password]').fill(changed)
  await mfa.locator('[name=totp]').fill(code(-30))
  await mfa.locator('button').click()
  await expect(page).toHaveURL(/login$/)
  await page.locator('[name=email]').fill(user)
  await page.locator('[name=password]').fill(changed)
  await page.locator('[name=totp]').fill(code(0))
  await page.locator('form button').click()
  await expect(page.locator('header')).toContainText('Browser User')
})
test('offline warning, recoverable read error and retry', async ({ page, context }) => {
  await signin(page)
  await expect(page.locator('.grid-4')).toBeVisible()
  await context.setOffline(true)
  await expect(page.locator('.offline')).toBeVisible()
  await context.setOffline(false)
  await expect(page.locator('.offline')).toHaveCount(0)
  await page.route('**/api/v1/accounts', (r) => r.fulfill({ status: 503, json: { code: 'NETWORK' } }))
  await page.reload()
  await expect(page.getByText('إعادة المحاولة')).toBeVisible()
  await page.unroute('**/api/v1/accounts')
  await page.getByText('إعادة المحاولة').click()
  await expect(page.locator('.grid-4')).toBeVisible()
})
test('reauthentication never replays the write, Escape cancels, fresh confirmation succeeds', async ({
  page,
}) => {
  await signin(page, 'abdullah.admin@sada.example', 'Admin#2026')
  await page.locator('a[href="/admin"]').click()
  let attempts = 0
  await page.route('**/api/v1/admin/settings', async (route) => {
    if (route.request().method() === 'PUT' && ++attempts === 1)
      return route.fulfill({ status: 403, json: { code: 'REAUTH_REQUIRED' } })
    await route.continue()
  })
  const form = page.locator('form').filter({ hasText: 'عتبة المراجعة الصوتية' })
  await form.locator('input').fill('0.61')
  const dialog = page.getByRole('dialog')
  const save = form.getByRole('button')
  await save.click()
  await expect(dialog).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  expect(attempts).toBe(0)
  await save.click()
  await dialog.getByText('تأكيد', { exact: true }).click()
  await dialog.locator('[name=password]').fill('Admin#2026')
  await dialog.getByRole('button', { name: 'تأكيد الهوية' }).click()
  await expect(page.locator('.toast')).toContainText('تم تأكيد')
  expect(attempts).toBe(1)
  await save.click()
  await dialog.getByText('تأكيد', { exact: true }).click()
  await expect(page.locator('.toast')).toContainText('تم الحفظ')
  expect(attempts).toBe(2)
})
test('one held transfer on double click, stale reviewer conflict and rejection release', async ({
  page,
  browser,
}) => {
  await signin(page, 'noura.otaibi@example.com')
  const balance = page.locator('.grid-4 .kpi').first()
  const before = await balance.innerText()
  await page.goto('/transfers/new')
  await page.getByLabel('رقم المستفيد').fill('100029485612')
  await page.getByLabel('مبلغ التحويل').fill('5001')
  await page.getByText('متابعة للتحقق').click()
  const code = await page.locator('.warn strong.mono').innerText()
  await page.locator('.otp input').first().fill(code)
  let attempts = 0
  page.on('request', (r) => {
    if (r.url().endsWith('/api/v1/transfers') && r.method() === 'POST') attempts++
  })
  const confirm = page.getByRole('button', { name: /تأكيد التحويل/ })
  await confirm.evaluate((button) => {
    if (!(button instanceof HTMLButtonElement)) throw new Error('Expected a submit button')
    button.click()
    button.click()
  })
  const ref = await page.locator('.result .ref').innerText()
  await expect(page.locator('.chip.HELD')).toBeVisible()
  expect(attempts).toBe(1)
  await page.goto('/statements')
  await expect(page.locator('.grid-4')).toBeVisible()
  await expect(page.getByText(ref)).toHaveCount(0)
  const reviewer = await browser.newPage()
  const admin = await browser.newPage()
  try {
    await signin(reviewer, 'maryam.review@sada.example', 'Reviewer#2026')
    await signin(admin, 'abdullah.admin@sada.example', 'Admin#2026')
    for (const staff of [admin, reviewer]) {
      await staff.getByRole('row').filter({ hasText: ref }).getByRole('link').click()
      await expect(staff.getByText('استلام الحالة', { exact: true })).toBeEnabled()
    }
    await reviewer.getByText('استلام الحالة', { exact: true }).click()
    await expect(reviewer.locator('textarea')).toBeVisible()
    await admin.getByText('استلام الحالة', { exact: true }).click()
    await expect(admin.locator('.error')).toBeVisible()
    await expect(admin.locator('textarea')).toHaveCount(0)
    await reviewer.locator('textarea').fill('تم رفض الطلب بعد مراجعة الأدلة')
    await reviewer.getByText('رفض', { exact: true }).click()
    await reviewer.getByRole('dialog').getByText('تأكيد', { exact: true }).click()
    await expect(reviewer.getByRole('row').filter({ hasText: ref })).toContainText('REJECTED')
    await page.goto('/')
    await expect(balance).toHaveText(before)
    await expect(page.getByRole('row').filter({ hasText: ref })).toContainText('CANCELLED')
    await page.goto('/statements')
    await expect(page.locator('.grid-4')).toBeVisible()
    await expect(page.getByText(ref)).toHaveCount(0)
  } finally {
    await admin.close()
    await reviewer.close()
  }
})
