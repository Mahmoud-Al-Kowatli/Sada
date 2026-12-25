import { test, expect, type Page } from '@playwright/test'
import { readFile } from 'node:fs/promises'
async function login(p: Page, email = 'ahmad.mansouri@example.com', password = 'Customer#2026') {
  await p.goto('/login')
  if ((await p.locator('html').getAttribute('lang')) !== 'en')
    await p.getByRole('button', { name: 'English' }).click()
  await p.locator('[name=email]').fill(email)
  await p.locator('[name=password]').fill(password)
  await p.getByRole('button', { name: 'Sign in' }).click()
  await expect(p.locator('header')).toBeVisible()
}
test('mobile directory, verified payment, statements, downloads, receipt and removal', async ({
  page: p,
}) => {
  await p.setViewportSize({ width: 375, height: 850 })
  await login(p)
  await p.getByRole('button', { name: 'Menu' }).click()
  await p.locator('nav').getByText('Beneficiaries').click()
  await p.getByText('Add beneficiary').click()
  await p.getByLabel('Recipient number').fill('١٠٠٠٥٨٣٢٩٠١٧')
  await p.getByLabel('Private nickname').fill('Family')
  await p.getByText('Confirm and save').click()
  await p.getByText('Edit nickname').click()
  await p.getByLabel('Private nickname').fill('Family account')
  await p.getByText('Confirm and save').click()
  await expect(p.locator('article')).toContainText('Family account')
  await p.getByRole('searchbox').fill('٩٠١٧')
  await p.getByRole('link', { name: 'Transfer', exact: true }).click()
  await expect(p.getByLabel('Recipient number')).toHaveValue('100058329017')
  await p.getByLabel('Transfer amount').fill('8.05')
  await p.getByText('Continue to verification').click()
  await p.getByLabel('Verification digit 1').fill(await p.locator('.warn strong').innerText())
  await p.getByRole('button', { name: /Confirm transfer/ }).click()
  const ref = await p.locator('.result .ref').innerText()
  await p.goto('/statements')
  await expect(p.getByRole('row').filter({ hasText: ref })).toContainText('8.05')
  for (const kind of ['CSV', 'PDF']) {
    const wait = p.waitForEvent('download')
    await p.getByText('Download ' + kind).click()
    const file = await wait
    const contents = await readFile(await file.path())
    expect(contents.toString()).toContain(kind === 'CSV' ? ref : '%PDF')
  }
  await p.getByText(ref).click()
  await expect(p).toHaveURL(/transfers\//)
  await p.goto('/beneficiaries')
  await p.getByText('Remove', { exact: true }).click()
  await p.getByRole('dialog').getByText('Confirm', { exact: true }).click()
  await expect(p.getByText('Beneficiary removed')).toBeVisible()
})
test('live changes, read state across tabs, persistence, reconnect and customer isolation', async ({
  page: p,
  context,
  browser,
}) => {
  await login(p)
  await p.goto('/notifications')
  await p.getByText('Mark all as read').click()
  await expect(p.locator('.notice.unread')).toHaveCount(0)
  const tab = await context.newPage()
  const second = await browser.newPage()
  try {
    let connections = 0
    await tab.route('**/notifications/stream', (route) =>
      ++connections === 1 ? route.abort() : route.continue(),
    )
    await tab.goto('/notifications')
    await expect.poll(() => connections).toBeGreaterThan(1)
    await login(second)
    await expect(p.locator('.notice.unread')).toHaveCount(1, { timeout: 9500 })
    await expect(tab.locator('.notice.unread')).toHaveCount(1, { timeout: 9500 })
    await p.locator('.notice.unread').getByText('Mark as read').click()
    await expect(tab.locator('.notice.unread')).toHaveCount(0, { timeout: 9500 })
    await p.getByText('Sign out').click()
    await login(p)
    await p.goto('/notifications')
    await expect(p.locator('.notice.unread')).toHaveCount(1)
    await p.getByText('Sign out').click()
    await login(p, 'khaled.salem@example.com')
    await p.goto('/notifications')
    await expect(p.getByText('New sign-in').first()).toBeVisible()
    await expect(p.getByText('8.05 SAR', { exact: false })).toHaveCount(0)
  } finally {
    await tab.close()
    await second.close()
  }
})
test('eligibility is rechecked if an administrator freezes the saved account', async ({
  page: p,
  browser,
}) => {
  await login(p)
  const admin = await browser.newPage(),
    recipient = await browser.newPage()
  await login(admin, 'abdullah.admin@sada.example', 'Admin#2026')
  await login(recipient, 'noura.otaibi@example.com')
  const [account] = await (await recipient.request.get('/api/v1/accounts')).json()
  async function write(page: Page, path: string, method: string, data: object) {
    const cookies = await page.context().cookies()
    const token = cookies.find((c) => c.name === 'sada_csrf')!.value
    const r = await page.request.fetch('/api/v1' + path, {
      method,
      data,
      headers: { 'X-CSRF-Token': token, 'X-Sada-Client': 'web' },
    })
    expect(r.ok(), await r.text()).toBe(true)
  }
  const freeze = (frozen: boolean) =>
    write(admin, '/admin/accounts/' + account.account_id + '/freeze', 'PUT', {
      frozen,
      reason: 'Eligibility check',
    })
  try {
    await write(p, '/beneficiaries', 'POST', {
      account_number: account.account_number,
      nickname: 'Temporary',
    })
    await p.goto('/transfers/new')
    await p.getByText('Saved beneficiaries').click()
    await p.getByText('Temporary').click()
    await expect(p.getByText(/Account verified/)).toBeVisible()
    await p.getByLabel('Transfer amount').fill('3')
    await freeze(true)
    await p.getByText('Continue to verification').click()
    await expect(p.getByRole('alert').first()).toBeVisible()
    await expect(p.locator('.otp')).toHaveCount(0)
  } finally {
    await freeze(false)
    await admin.close()
    await recipient.close()
  }
})
