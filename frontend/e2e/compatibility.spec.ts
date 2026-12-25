import { test, expect, type Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
async function accessible(page: Page) {
  const { violations } = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
    .analyze()
  expect.soft(violations.map((v) => [v.id, v.nodes.map((n) => n.target)])).toEqual([])
}
test('RTL and LTR, keyboard, responsive sizes, accessibility and transfer verification', async ({
  page,
  browserName,
}) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto('/login')
  await expect(page.getByRole('heading', { name: 'أهلاً بك في صَدى' })).toBeVisible()
  if (browserName === 'chromium') await accessible(page)
  await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: 'English' })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.locator('html')).toHaveAttribute('dir', 'ltr')
  await page.reload()
  await page.getByLabel('Email').fill('noura.otaibi@example.com')
  await page.getByLabel('Password', { exact: true }).fill('Customer#2026')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.locator('.grid-4')).toContainText('1000 5832 9017')
  for (const language of ['en', 'ar']) {
    for (const width of [320, 375, 390, 430, 768, 1024, 1440, 1920]) {
      await page.setViewportSize({ width, height: 850 })
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
        language + ' ' + width,
      ).toBeLessThanOrEqual(width)
    }
    if (browserName === 'chromium') await accessible(page)
    for (const path of ['/beneficiaries', '/statements', '/notifications']) {
      await page.goto(path)
      await expect(page.locator('main h1')).toBeVisible()
      await expect(page.locator('.skeleton')).toHaveCount(0)
      for (const width of [1920, 1440, 1024, 768, 430, 390, 375, 320]) {
        await page.setViewportSize({ width, height: 850 })
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth),
          path + language + width,
        ).toBeLessThanOrEqual(width)
      }
      if (browserName === 'chromium') await accessible(page)
    }
    await page.goto('/')
    await page.setViewportSize({ width: 1440, height: 850 })
    await page.locator('.language').click()
  }
  await page.getByRole('link', { name: /New internal transfer/ }).click()
  await page.getByLabel('Recipient number').fill('١٠٠٠٧١٢٣٤٤٥٥')
  await page.getByLabel('Transfer amount').fill('١٢٫٥٠')
  if (browserName === 'chromium') await accessible(page)
  await page.getByRole('button', { name: 'Continue to verification' }).click()
  const code = await page.locator('.warn strong').innerText()
  await page.getByLabel('Verification digit 1').fill(code)
  await page.getByRole('button', { name: /Confirm transfer/ }).click()
  await expect(page.locator('.result')).toContainText('12.50 SAR')
  await page.getByText('Sign out').click()
  await expect(page).toHaveURL(/login$/)
  expect(errors).toEqual([])
})
