import { test, expect, type Page } from '@playwright/test'
test('LiveKit carries both microphones while an unavailable scorer processes server windows', async ({
  page,
  browser,
  request,
}) => {
  const agent = await browser.newPage()
  async function connect(p: Page, email: string, password: string) {
    await p.goto('/login')
    await p.locator('[type=email]').fill(email)
    await p.locator('[type=password]').fill(password)
    await p.getByRole('button', { name: 'تسجيل الدخول' }).click()
    await p.getByRole('link', { name: 'الدعم المباشر' }).click()
  }
  let samples = 0
  page.on('request', (r) => {
    if (r.url().includes('/sample')) samples++
  })
  try {
    await connect(page, 'ahmad.mansouri@example.com', 'Customer#2026')
    await connect(agent, 'maryam.review@sada.example', 'Reviewer#2026')
    await page.getByRole('checkbox').check()
    await page.getByText('اتصال بالدعم', { exact: true }).click()
    await agent.getByText('رد على المكالمة').click()
    for (const p of [agent, page]) {
      await expect(p.getByText('المكالمة متصلة')).toBeVisible({ timeout: 20000 })
      await expect
        .poll(() =>
          p
            .locator('audio')
            .evaluate(
              (el) => ((el as HTMLAudioElement).srcObject as MediaStream)?.getAudioTracks()[0].readyState,
            ),
        )
        .toBe('live')
    }
    await expect
      .poll(async () => await (await request.get('http://127.0.0.1:58062/test-score-received')).json(), {
        timeout: 25000,
      })
      .toBe(true)
    await expect(agent.getByText(/التقييم غير متاح/)).toBeVisible()
    expect(samples).toBe(0)
    await agent.getByText('إنهاء المكالمة').click()
    await expect(page.getByText('انتهت المكالمة')).toBeVisible()
  } finally {
    await agent.close()
  }
})
