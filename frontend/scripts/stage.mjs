// Use only with the isolated local stack from ops/stage.py.
// The Python smoke check verifies the generated certificate separately.
import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { chromium } from '@playwright/test'

const browser = await chromium.launch(process.platform === 'win32' ? { channel: 'chrome' } : {})
try {
  const page = await browser.newPage({
    baseURL: 'https://127.0.0.1:58443',
    ignoreHTTPSErrors: true,
    viewport: { width: 375, height: 840 },
  })
  page.setDefaultTimeout(15000)
  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text().slice(0, 95))
  })
  await page.goto('/register')
  const password = randomUUID() + '!3'
  const registration = {
    email: randomUUID() + '@example.com',
    full_name: 'TLS Check',
    password,
    confirm: password,
  }
  for (const [name, value] of Object.entries(registration)) {
    await page.locator('[name=' + name + ']').fill(value)
  }
  await page.getByRole('checkbox').check()
  await page.locator('form button').click()
  await page.locator('.grid-4').waitFor()
  const stream = page.waitForResponse(
    (response) => response.url().endsWith('/notifications/stream') && response.status() === 200,
  )
  await page.goto('/notifications')
  await stream
  await page.locator('.notice.unread').first().waitFor()
  await page.locator('.notice button').first().click()
  await page.locator('.notice.unread').waitFor({ state: 'detached' })
  await page.evaluate(() => document.fonts.ready)
  assert.ok(
    await page.evaluate(() =>
      Array.from(document.fonts).some((font) => font.family === 'Cairo' && font.status === 'loaded'),
    ),
  )
  await page.goto('/statements')
  const download = page.waitForEvent('download')
  await page.getByText('تنزيل PDF').click()
  const pdf = await download
  assert.equal(pdf.suggestedFilename(), 'SADA-statement.pdf')
  assert.equal(await pdf.failure(), null)
  await page.getByText('خروج', { exact: true }).click()
  await page.waitForURL('**/login')
  assert.deepEqual(errors, [])
  console.log('HTTPS registration, live inbox, local Cairo, Arabic PDF and logout passed')
} finally {
  await browser.close()
}
